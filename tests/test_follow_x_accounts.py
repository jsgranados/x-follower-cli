#!/usr/bin/env python3
"""
Unit tests for X Follower CLI tool.

These tests focus on input validation, data processing, and API call assembly
without making actual API calls.
"""

import json
import os
import tempfile
import unittest
from unittest.mock import Mock, patch, MagicMock
from typing import Dict, List

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from follow_x_accounts import XFollowerCLI, XAPIError


class TestInputValidation(unittest.TestCase):
    """Test input validation and parsing functionality."""
    
    def setUp(self):
        self.cli = XFollowerCLI()
        
    def test_load_valid_json(self):
        """Test loading valid JSON files."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump({"usernames": ["test"]}, f)
            temp_path = f.name
            
        try:
            result = self.cli.load_input(temp_path)
            self.assertEqual(result, {"usernames": ["test"]})
        finally:
            os.unlink(temp_path)
            
    def test_load_invalid_json(self):
        """Test loading invalid JSON files."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write('{"invalid": json}')
            temp_path = f.name
            
        try:
            with self.assertRaises(XAPIError) as cm:
                self.cli.load_input(temp_path)
            self.assertIn("Invalid JSON", str(cm.exception))
        finally:
            os.unlink(temp_path)
            
    def test_load_nonexistent_file(self):
        """Test loading non-existent file."""
        with self.assertRaises(XAPIError) as cm:
            self.cli.load_input("/nonexistent/file.json")
        self.assertIn("Input file not found", str(cm.exception))
        
    def test_validate_usernames_input(self):
        """Test validation of usernames input."""
        data = {"usernames": ["jack", "TwitterDev", "example"]}
        field, values = self.cli.validate_input(data)
        self.assertEqual(field, "usernames")
        self.assertEqual(values, ["jack", "twitterdev", "example"])
        
    def test_validate_user_ids_input(self):
        """Test validation of user_ids input."""
        data = {"user_ids": ["12", "345", "678"]}
        field, values = self.cli.validate_input(data)
        self.assertEqual(field, "user_ids")
        self.assertEqual(values, ["12", "345", "678"])
        
    def test_validate_username_normalization(self):
        """Test username normalization (lowercase, @ stripping)."""
        data = {"usernames": ["@Jack", " TwitterDev ", "@EXAMPLE"]}
        field, values = self.cli.validate_input(data)
        self.assertEqual(values, ["jack", "twitterdev", "example"])
        
    def test_validate_deduplication(self):
        """Test deduplication while preserving order."""
        data = {"usernames": ["jack", "example", "jack", "TwitterDev", "example"]}
        field, values = self.cli.validate_input(data)
        self.assertEqual(values, ["jack", "example", "twitterdev"])
        
    def test_validate_empty_input(self):
        """Test validation with empty arrays."""
        with self.assertRaises(XAPIError) as cm:
            self.cli.validate_input({"usernames": []})
        self.assertIn("non-empty array", str(cm.exception))
        
    def test_validate_invalid_structure(self):
        """Test validation with invalid data structures."""
        # Not a dict
        with self.assertRaises(XAPIError):
            self.cli.validate_input(["not", "a", "dict"])
            
        # Multiple fields
        with self.assertRaises(XAPIError):
            self.cli.validate_input({"usernames": ["a"], "user_ids": ["1"]})
            
        # No valid fields
        with self.assertRaises(XAPIError):
            self.cli.validate_input({"invalid_field": ["a"]})
            
    def test_validate_field_override(self):
        """Test field override functionality."""
        data = {"usernames": ["jack"], "user_ids": ["123"]}
        
        # Should fail with both fields present
        with self.assertRaises(XAPIError):
            self.cli.validate_input(data)
            
        # But work when specifying field
        field, values = self.cli.validate_input(data, "usernames")
        self.assertEqual(field, "usernames")
        self.assertEqual(values, ["jack"])
        
    def test_validate_invalid_values(self):
        """Test validation with invalid values."""
        # Non-string values
        with self.assertRaises(XAPIError):
            self.cli.validate_input({"usernames": ["valid", 123, "also_valid"]})
            
        # Empty strings
        with self.assertRaises(XAPIError):
            self.cli.validate_input({"usernames": ["valid", "", "also_valid"]})


class TestUsernameResolution(unittest.TestCase):
    """Test username resolution functionality."""
    
    def setUp(self):
        self.cli = XFollowerCLI()
        self.cli.session = Mock()
        
    def test_resolve_usernames_success(self):
        """Test successful username resolution."""
        # Mock API response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [
                {"id": "12", "username": "jack"},
                {"id": "783214", "username": "TwitterDev"}
            ]
        }
        self.cli.session.get.return_value = mock_response
        
        usernames = ["jack", "twitterdev"]
        result = self.cli.resolve_usernames(usernames)
        
        self.assertEqual(len(result), 2)
        self.assertEqual(result["jack"]["user_id"], "12")
        self.assertEqual(result["jack"]["username"], "jack")
        self.assertTrue(result["jack"]["found"])
        
    def test_resolve_usernames_not_found(self):
        """Test username resolution with not found users."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [
                {"id": "12", "username": "jack"}
            ],
            "errors": [
                {"title": "Not Found Error", "detail": "Could not find username nonexistent"}
            ]
        }
        self.cli.session.get.return_value = mock_response
        
        usernames = ["jack", "nonexistent"]
        result = self.cli.resolve_usernames(usernames)
        
        self.assertEqual(len(result), 2)
        self.assertTrue(result["jack"]["found"])
        self.assertFalse(result["nonexistent"]["found"])
        self.assertEqual(result["nonexistent"]["error"], "User not found")
        
    def test_resolve_usernames_batching(self):
        """Test that usernames are batched correctly."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"data": []}
        self.cli.session.get.return_value = mock_response
        
        # Create 150 usernames (should result in 2 API calls)
        usernames = [f"user{i}" for i in range(150)]
        self.cli.resolve_usernames(usernames)
        
        # Should have made 2 calls (100 + 50)
        self.assertEqual(self.cli.session.get.call_count, 2)
        
        # Check first call had 100 usernames
        first_call = self.cli.session.get.call_args_list[0]
        first_params = first_call[1]['params']
        self.assertEqual(len(first_params['usernames'].split(',')), 100)


class TestFollowLogic(unittest.TestCase):
    """Test follow functionality without making actual API calls."""
    
    def setUp(self):
        self.cli = XFollowerCLI()
        self.cli.session = Mock()
        self.cli.source_user_id = "123456"
        
    def test_follow_user_success(self):
        """Test successful follow operation."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": {"following": True}
        }
        self.cli.session.post.return_value = mock_response
        
        result, status, error = self.cli.follow_user("target_user_id")
        
        self.assertEqual(result, "followed")
        self.assertEqual(status, 200)
        self.assertEqual(error, "")
        
    def test_follow_user_pending(self):
        """Test follow operation resulting in pending status."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": {"pending": True}
        }
        self.cli.session.post.return_value = mock_response
        
        result, status, error = self.cli.follow_user("target_user_id")
        
        self.assertEqual(result, "pending")
        self.assertEqual(status, 200)
        self.assertEqual(error, "")
        
    def test_follow_user_forbidden(self):
        """Test follow operation with forbidden error."""
        mock_response = Mock()
        mock_response.status_code = 403
        mock_response.json.return_value = {
            "errors": [{"message": "Insufficient permissions"}]
        }
        self.cli.session.post.return_value = mock_response
        
        result, status, error = self.cli.follow_user("target_user_id")
        
        self.assertEqual(result, "error")
        self.assertEqual(status, 403)
        self.assertIn("Insufficient permissions", error)
        
    def test_follow_user_rate_limited(self):
        """Test follow operation with rate limiting."""
        mock_response = Mock()
        mock_response.status_code = 429
        self.cli.session.post.return_value = mock_response
        
        result, status, error = self.cli.follow_user("target_user_id")
        
        self.assertEqual(result, "rate_limited")
        self.assertEqual(status, 429)
        
    @patch('time.sleep')
    def test_exponential_backoff(self, mock_sleep):
        """Test exponential backoff calculation."""
        # Test backoff for different attempts
        self.cli.exponential_backoff(0)  # Should be ~1 second
        self.cli.exponential_backoff(1)  # Should be ~2 seconds
        self.cli.exponential_backoff(5)  # Should be capped at max_delay
        
        # Verify sleep was called 3 times
        self.assertEqual(mock_sleep.call_count, 3)
        
        # Check that delays increase
        call_args = [call[0][0] for call in mock_sleep.call_args_list]
        self.assertLess(call_args[0], call_args[1])


class TestReporting(unittest.TestCase):
    """Test report generation functionality."""
    
    def setUp(self):
        self.cli = XFollowerCLI()
        self.cli.setup_logging("ERROR")  # Suppress logs during tests
        
    def test_write_csv_report(self):
        """Test CSV report generation."""
        results = [
            {
                "input": "jack",
                "resolved_username": "jack",
                "resolved_user_id": "12",
                "result": "followed",
                "http_status": 200,
                "error_message": ""
            }
        ]
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            temp_path = f.name
            
        try:
            self.cli.write_report(results, temp_path)
            
            # Verify file was created and contains correct data
            with open(temp_path, 'r') as f:
                content = f.read()
                self.assertIn("input,resolved_username", content)  # Header
                self.assertIn("jack,jack,12,followed,200", content)  # Data
        finally:
            os.unlink(temp_path)
            
    def test_write_json_report(self):
        """Test JSON report generation."""
        results = [
            {
                "input": "jack",
                "resolved_username": "jack",
                "resolved_user_id": "12",
                "result": "followed",
                "http_status": 200,
                "error_message": ""
            }
        ]
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            temp_path = f.name
            
        try:
            self.cli.write_report(results, temp_path)
            
            # Verify file was created and contains correct JSON
            with open(temp_path, 'r') as f:
                loaded_data = json.load(f)
                self.assertEqual(loaded_data, results)
        finally:
            os.unlink(temp_path)


class TestErrorHandling(unittest.TestCase):
    """Test error handling scenarios."""
    
    def setUp(self):
        self.cli = XFollowerCLI()
        
    def test_missing_env_variables(self):
        """Test behavior when environment variables are missing."""
        # Clear environment variables
        env_vars = ["X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET"]
        old_values = {}
        
        for var in env_vars:
            old_values[var] = os.environ.get(var)
            if var in os.environ:
                del os.environ[var]
                
        try:
            with self.assertRaises(XAPIError) as cm:
                self.cli.setup_auth()
            self.assertIn("Missing required environment variables", str(cm.exception))
        finally:
            # Restore environment variables
            for var, value in old_values.items():
                if value is not None:
                    os.environ[var] = value


if __name__ == '__main__':
    unittest.main()