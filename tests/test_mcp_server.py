"""
Test suite for the Enhanced MCP Stock Server.

This module contains unit tests for the MCP server functionality including
stock price retrieval, CSV fallback, data validation, and error handling.
"""

import pytest
import pandas as pd
import os
import tempfile
from unittest.mock import Mock, patch, MagicMock
from typing import Optional, Tuple

# Import the modules to test
import sys
sys.path.append('..')
from mcp_server import (
    validate_stock_symbol,
    get_price_from_csv,
    get_stock_price_with_fallback,
    StockDataError
)

class TestStockSymbolValidation:
    """Test cases for stock symbol validation."""
    
    def test_valid_symbols(self):
        """Test validation of valid stock symbols."""
        assert validate_stock_symbol("AAPL") == "AAPL"
        assert validate_stock_symbol("aapl") == "AAPL"
        assert validate_stock_symbol("  MSFT  ") == "MSFT"
        assert validate_stock_symbol("BRK-B") == "BRK-B"
    
    def test_invalid_symbols(self):
        """Test validation of invalid stock symbols."""
        with pytest.raises(StockDataError):
            validate_stock_symbol("")
        
        with pytest.raises(StockDataError):
            validate_stock_symbol(None)
        
        with pytest.raises(StockDataError):
            validate_stock_symbol("TOOLONGSYMBOL")
    
    def test_symbol_normalization(self):
        """Test that symbols are properly normalized."""
        assert validate_stock_symbol("aapl") == "AAPL"
        assert validate_stock_symbol("  msft  ") == "MSFT"

class TestCSVDataHandling:
    """Test cases for CSV data handling."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.test_csv_content = """symbol,price,last_updated
AAPL,150.25,2024-01-15
MSFT,380.50,2024-01-15
GOOGL,140.75,2024-01-15"""
    
    def test_csv_reading_success(self):
        """Test successful CSV reading."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write(self.test_csv_content)
            f.flush()
            
            # Mock the CSV_FILE_PATH
            with patch('mcp_server.CSV_FILE_PATH', f.name):
                result = get_price_from_csv("AAPL")
                assert result == (150.25, "2024-01-15")
                
                result = get_price_from_csv("MSFT")
                assert result == (380.50, "2024-01-15")
                
                result = get_price_from_csv("UNKNOWN")
                assert result is None
        
        # Clean up
        os.unlink(f.name)
    
    def test_csv_file_not_found(self):
        """Test handling of missing CSV file."""
        with patch('mcp_server.CSV_FILE_PATH', 'nonexistent.csv'):
            result = get_price_from_csv("AAPL")
            assert result is None
    
    def test_csv_malformed_data(self):
        """Test handling of malformed CSV data."""
        malformed_content = """symbol,price
AAPL,not_a_number
MSFT,380.50"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write(malformed_content)
            f.flush()
            
            with patch('mcp_server.CSV_FILE_PATH', f.name):
                with pytest.raises(StockDataError):
                    get_price_from_csv("AAPL")
        
        os.unlink(f.name)
    
    def test_csv_missing_columns(self):
        """Test handling of CSV with missing required columns."""
        incomplete_content = """symbol,price
AAPL,150.25
MSFT,380.50"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write(incomplete_content)
            f.flush()
            
            with patch('mcp_server.CSV_FILE_PATH', f.name):
                with pytest.raises(StockDataError):
                    get_price_from_csv("AAPL")
        
        os.unlink(f.name)

class TestStockPriceFallback:
    """Test cases for stock price retrieval with fallback."""
    
    @patch('mcp_server.yf.Ticker')
    def test_yfinance_success(self, mock_ticker):
        """Test successful Yahoo Finance data retrieval."""
        # Mock successful yfinance response
        mock_ticker_instance = Mock()
        mock_ticker.return_value = mock_ticker_instance
        
        # Mock history data
        mock_history = pd.DataFrame({
            'Close': [150.25]
        })
        mock_ticker_instance.history.return_value = mock_history
        
        price, source, updated = get_stock_price_with_fallback("AAPL")
        
        assert price == 150.25
        assert source == 'yfinance'
        assert updated is None
    
    @patch('mcp_server.yf.Ticker')
    @patch('mcp_server.get_price_from_csv')
    def test_fallback_to_csv(self, mock_csv, mock_ticker):
        """Test fallback to CSV when Yahoo Finance fails."""
        # Mock yfinance failure
        mock_ticker.side_effect = Exception("Network error")
        
        # Mock CSV success
        mock_csv.return_value = (150.25, "2024-01-15")
        
        price, source, updated = get_stock_price_with_fallback("AAPL")
        
        assert price == 150.25
        assert source == 'csv'
        assert updated == "2024-01-15"
    
    @patch('mcp_server.yf.Ticker')
    @patch('mcp_server.get_price_from_csv')
    def test_both_sources_fail(self, mock_csv, mock_ticker):
        """Test when both Yahoo Finance and CSV fail."""
        # Mock both failures
        mock_ticker.side_effect = Exception("Network error")
        mock_csv.return_value = None
        
        price, source, updated = get_stock_price_with_fallback("AAPL")
        
        assert price is None
        assert source == 'none'
        assert updated is None

class TestErrorHandling:
    """Test cases for error handling."""
    
    def test_stock_data_error_inheritance(self):
        """Test that StockDataError is properly defined."""
        error = StockDataError("Test error")
        assert isinstance(error, Exception)
        assert str(error) == "Test error"

@pytest.fixture
def sample_csv_file():
    """Fixture to create a temporary CSV file for testing."""
    content = """symbol,price,last_updated
AAPL,150.25,2024-01-15
MSFT,380.50,2024-01-15
GOOGL,140.75,2024-01-15"""
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
        f.write(content)
        f.flush()
        yield f.name
    
    os.unlink(f.name)

def test_integration_csv_fallback(sample_csv_file):
    """Integration test for CSV fallback functionality."""
    with patch('mcp_server.CSV_FILE_PATH', sample_csv_file):
        with patch('mcp_server.yf.Ticker') as mock_ticker:
            # Mock yfinance failure
            mock_ticker.side_effect = Exception("Network error")
            
            # Test fallback works
            price, source, updated = get_stock_price_with_fallback("AAPL")
            assert price == 150.25
            assert source == 'csv'
            assert updated == "2024-01-15"

if __name__ == "__main__":
    pytest.main([__file__])