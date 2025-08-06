#!/usr/bin/env python3
"""
X/Twitter Account Follower CLI Tool

A production-ready CLI tool to follow Twitter/X accounts from a JSON list
using the official X API v2 with OAuth 1.0a authentication.
"""

import argparse
import csv
import json
import logging
import os
import random
import sys
import time
from typing import Dict, List, Optional, Tuple, Union
from urllib.parse import urlencode

import requests
from requests_oauthlib import OAuth1Session


class XAPIError(Exception):
    """Custom exception for X API related errors."""
    pass


class XFollowerCLI:
    """Main CLI class for following X accounts."""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.session: Optional[OAuth1Session] = None
        self.source_user_id: Optional[str] = None
        self.source_username: Optional[str] = None
        
    def setup_logging(self, level: str = "INFO") -> None:
        """Setup logging configuration."""
        logging.basicConfig(
            level=getattr(logging, level.upper()),
            format="%(asctime)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        
    def setup_auth(self) -> None:
        """Setup OAuth 1.0a authentication from environment variables."""
        required_vars = [
            "X_API_KEY", "X_API_SECRET", 
            "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET"
        ]
        
        missing_vars = [var for var in required_vars if not os.getenv(var)]
        if missing_vars:
            raise XAPIError(
                f"Missing required environment variables: {', '.join(missing_vars)}. "
                "Please set all required X API credentials."
            )
            
        self.session = OAuth1Session(
            os.getenv("X_API_KEY"),
            client_secret=os.getenv("X_API_SECRET"),
            resource_owner_key=os.getenv("X_ACCESS_TOKEN"),
            resource_owner_secret=os.getenv("X_ACCESS_TOKEN_SECRET")
        )
        
    def load_input(self, filepath: str) -> Dict:
        """Load and validate JSON input file."""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except FileNotFoundError:
            raise XAPIError(f"Input file not found: {filepath}")
        except json.JSONDecodeError as e:
            raise XAPIError(f"Invalid JSON in {filepath}: {e}")
            
        return data
        
    def validate_input(self, data: Dict, field: Optional[str] = None) -> Tuple[str, List[str]]:
        """Validate input data structure and return field type and values."""
        if not isinstance(data, dict):
            raise XAPIError("Input must be a JSON object")
            
        valid_fields = ["usernames", "user_ids"]
        present_fields = [f for f in valid_fields if f in data]
        
        if len(present_fields) != 1:
            raise XAPIError(
                f"Input must contain exactly one of: {', '.join(valid_fields)}"
            )
            
        field_name = present_fields[0]
        if field and field != field_name:
            if field not in valid_fields:
                raise XAPIError(f"Invalid field '{field}'. Must be one of: {', '.join(valid_fields)}")
            if field not in data:
                raise XAPIError(f"Specified field '{field}' not found in input")
            field_name = field
            
        values = data[field_name]
        if not isinstance(values, list) or not values:
            raise XAPIError(f"Field '{field_name}' must be a non-empty array")
            
        # Normalize and deduplicate while preserving order
        normalized = []
        seen = set()
        
        for value in values:
            if not isinstance(value, str) or not value.strip():
                raise XAPIError(f"All values in '{field_name}' must be non-empty strings")
                
            # Normalize usernames
            if field_name == "usernames":
                norm_value = value.strip().lower().lstrip('@')
            else:
                norm_value = value.strip()
                
            if norm_value not in seen:
                normalized.append(norm_value)
                seen.add(norm_value)
                
        if not normalized:
            raise XAPIError("No valid values found after normalization")
            
        return field_name, normalized
        
    def get_source_user(self) -> None:
        """Get authenticated user's information."""
        url = "https://api.x.com/2/users/me"
        
        try:
            response = self.session.get(url, timeout=15)
            response.raise_for_status()
            data = response.json()
            
            if "data" not in data:
                raise XAPIError("Failed to get user information from API response")
                
            self.source_user_id = data["data"]["id"]
            self.source_username = data["data"]["username"]
            
            self.logger.info(f"Authenticated as @{self.source_username} (ID: {self.source_user_id})")
            
        except requests.exceptions.RequestException as e:
            raise XAPIError(f"Failed to get authenticated user info: {e}")
            
    def resolve_usernames(self, usernames: List[str]) -> Dict[str, Dict]:
        """Resolve usernames to user IDs in batches."""
        resolved = {}
        
        # Process in batches of 100 (API limit)
        for i in range(0, len(usernames), 100):
            batch = usernames[i:i+100]
            self.logger.info(f"Resolving usernames batch {i//100 + 1}: {len(batch)} usernames")
            
            url = "https://api.x.com/2/users/by"
            params = {
                "usernames": ",".join(batch),
                "user.fields": "id,username"
            }
            
            try:
                response = self.session.get(url, params=params, timeout=15)
                response.raise_for_status()
                data = response.json()
                
                # Process found users
                if "data" in data:
                    for user in data["data"]:
                        username = user["username"].lower()
                        resolved[username] = {
                            "user_id": user["id"],
                            "username": user["username"],
                            "found": True
                        }
                        
                # Process not found users
                if "errors" in data:
                    for error in data["errors"]:
                        if error.get("title") == "Not Found Error":
                            # Extract username from error detail if available
                            detail = error.get("detail", "")
                            if "username" in detail:
                                username = detail.split("username")[1].strip().strip("[]'\"")
                                if username in batch:
                                    resolved[username.lower()] = {
                                        "user_id": None,
                                        "username": username,
                                        "found": False,
                                        "error": "User not found"
                                    }
                                    
                # Mark any remaining usernames as not found
                found_usernames = {u["username"].lower() for u in data.get("data", [])}
                for username in batch:
                    if username.lower() not in resolved and username.lower() not in found_usernames:
                        resolved[username.lower()] = {
                            "user_id": None,
                            "username": username,
                            "found": False,
                            "error": "User not found"
                        }
                        
            except requests.exceptions.RequestException as e:
                self.logger.error(f"Failed to resolve usernames batch: {e}")
                # Mark all usernames in this batch as errors
                for username in batch:
                    resolved[username.lower()] = {
                        "user_id": None,
                        "username": username,
                        "found": False,
                        "error": f"API error: {e}"
                    }
                    
        return resolved
        
    def follow_user(self, target_user_id: str, timeout: int = 15) -> Tuple[str, int, str]:
        """Follow a single user. Returns (result, http_status, error_message)."""
        url = f"https://api.x.com/2/users/{self.source_user_id}/following"
        data = {"target_user_id": target_user_id}
        
        try:
            response = self.session.post(url, json=data, timeout=timeout)
            
            if response.status_code in [200, 201]:
                result_data = response.json()
                if result_data.get("data", {}).get("following"):
                    return "followed", response.status_code, ""
                elif result_data.get("data", {}).get("pending"):
                    return "pending", response.status_code, ""
                else:
                    return "error", response.status_code, "Unexpected API response"
                    
            elif response.status_code == 403:
                error_msg = "Forbidden - check API permissions/plan"
                try:
                    error_data = response.json()
                    if "errors" in error_data:
                        error_msg = error_data["errors"][0].get("message", error_msg)
                except:
                    pass
                return "error", response.status_code, error_msg
                
            elif response.status_code == 429:
                return "rate_limited", response.status_code, "Rate limit exceeded"
                
            else:
                error_msg = f"HTTP {response.status_code}"
                try:
                    error_data = response.json()
                    if "errors" in error_data:
                        error_msg = error_data["errors"][0].get("message", error_msg)
                except:
                    pass
                return "error", response.status_code, error_msg
                
        except requests.exceptions.RequestException as e:
            return "error", 0, str(e)
            
    def exponential_backoff(self, attempt: int, base_delay: float = 1.0, max_delay: float = 60.0) -> None:
        """Perform exponential backoff with jitter."""
        delay = min(base_delay * (2 ** attempt), max_delay)
        jitter = random.uniform(0, delay * 0.1)
        time.sleep(delay + jitter)
        
    def follow_targets(self, targets: List[Dict], max_per_minute: int = 30, 
                      timeout: int = 15, dry_run: bool = False, strict: bool = False,
                      resume_from: Optional[str] = None) -> List[Dict]:
        """Follow target users with rate limiting and error handling."""
        results = []
        follow_delay = 60.0 / max_per_minute if max_per_minute > 0 else 0
        
        # Find resume point
        start_index = 0
        if resume_from:
            for i, target in enumerate(targets):
                if (target.get("username", "").lower() == resume_from.lower() or 
                    target.get("user_id") == resume_from):
                    start_index = i
                    self.logger.info(f"Resuming from index {i}: {resume_from}")
                    break
                    
        for i, target in enumerate(targets[start_index:], start=start_index):
            result = {
                "input": target["input"],
                "resolved_username": target.get("username"),
                "resolved_user_id": target.get("user_id"),
                "result": "error",
                "http_status": 0,
                "error_message": ""
            }
            
            if not target.get("found", False):
                result["result"] = "not_found"
                result["error_message"] = target.get("error", "User not found")
                results.append(result)
                continue
                
            if dry_run:
                result["result"] = "dry_run"
                result["error_message"] = "Dry run - no action taken"
                results.append(result)
                self.logger.info(f"[DRY RUN] Would follow @{target['username']} (ID: {target['user_id']})")
                continue
                
            user_id = target["user_id"]
            max_retries = 3
            
            for attempt in range(max_retries + 1):
                follow_result, status, error = self.follow_user(user_id, timeout)
                
                if follow_result == "rate_limited" and attempt < max_retries:
                    self.logger.warning(f"Rate limited, retrying in backoff... (attempt {attempt + 1})")
                    self.exponential_backoff(attempt)
                    continue
                elif follow_result in ["followed", "pending"]:
                    result["result"] = follow_result
                    result["http_status"] = status
                    self.logger.info(f"Successfully {follow_result} @{target['username']}")
                    break
                else:
                    result["result"] = follow_result if follow_result != "rate_limited" else "error"
                    result["http_status"] = status
                    result["error_message"] = error
                    
                    if follow_result == "rate_limited":
                        self.logger.error(f"Rate limit exceeded after retries for @{target['username']}")
                    else:
                        self.logger.error(f"Failed to follow @{target['username']}: {error}")
                    break
                    
            results.append(result)
            
            if strict and result["result"] not in ["followed", "pending", "dry_run"]:
                raise XAPIError(f"Strict mode: Failed to follow @{target['username']}: {result['error_message']}")
                
            # Rate limiting delay between follows
            if not dry_run and follow_delay > 0 and i < len(targets) - 1:
                time.sleep(follow_delay)
                
        return results
        
    def write_report(self, results: List[Dict], filepath: str) -> None:
        """Write results to CSV or JSON report file."""
        if not results:
            self.logger.warning("No results to write")
            return
            
        if filepath.lower().endswith('.json'):
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(results, f, indent=2, ensure_ascii=False)
        else:
            # Default to CSV
            fieldnames = ["input", "resolved_username", "resolved_user_id", 
                         "result", "http_status", "error_message"]
            with open(filepath, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(results)
                
        self.logger.info(f"Report written to {filepath}")
        
    def print_summary(self, results: List[Dict]) -> None:
        """Print summary statistics."""
        if not results:
            return
            
        total = len(results)
        followed = sum(1 for r in results if r["result"] == "followed")
        pending = sum(1 for r in results if r["result"] == "pending")
        already_following = sum(1 for r in results if r["result"] == "already_following")
        not_found = sum(1 for r in results if r["result"] == "not_found")
        errors = sum(1 for r in results if r["result"] == "error")
        dry_run = sum(1 for r in results if r["result"] == "dry_run")
        
        self.logger.info("=" * 50)
        self.logger.info("SUMMARY")
        self.logger.info("=" * 50)
        self.logger.info(f"Total accounts processed: {total}")
        if dry_run > 0:
            self.logger.info(f"Dry run accounts: {dry_run}")
        else:
            self.logger.info(f"Successfully followed: {followed}")
            self.logger.info(f"Pending approval: {pending}")
            self.logger.info(f"Already following: {already_following}")
        self.logger.info(f"Not found: {not_found}")
        self.logger.info(f"Errors: {errors}")
        
    def run(self, args) -> int:
        """Main execution method."""
        try:
            self.setup_logging(args.log_level)
            self.setup_auth()
            self.get_source_user()
            
            # Load and validate input
            data = self.load_input(args.input)
            field_type, values = self.validate_input(data, args.field)
            
            self.logger.info(f"Processing {len(values)} {field_type}")
            
            # Prepare targets list
            targets = []
            
            if field_type == "usernames":
                # Resolve usernames to user IDs
                resolved = self.resolve_usernames(values)
                for username in values:
                    user_info = resolved.get(username.lower(), {})
                    targets.append({
                        "input": username,
                        "username": user_info.get("username", username),
                        "user_id": user_info.get("user_id"),
                        "found": user_info.get("found", False),
                        "error": user_info.get("error", "")
                    })
            else:
                # Use user IDs directly
                for user_id in values:
                    targets.append({
                        "input": user_id,
                        "username": None,
                        "user_id": user_id,
                        "found": True,
                        "error": ""
                    })
                    
            # Follow targets
            results = self.follow_targets(
                targets,
                max_per_minute=args.max_per_minute,
                timeout=args.timeout,
                dry_run=args.dry_run,
                strict=args.strict,
                resume_from=args.resume_from
            )
            
            # Write report if specified
            if args.report:
                self.write_report(results, args.report)
                
            # Print summary
            self.print_summary(results)
            
            # Return non-zero if there were errors and not in dry-run mode
            if not args.dry_run:
                error_count = sum(1 for r in results if r["result"] == "error")
                return 1 if error_count > 0 else 0
            else:
                return 0
                
        except XAPIError as e:
            self.logger.error(f"Error: {e}")
            return 1
        except KeyboardInterrupt:
            self.logger.info("Operation cancelled by user")
            return 130
        except Exception as e:
            self.logger.error(f"Unexpected error: {e}")
            return 1


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Follow Twitter/X accounts from a JSON list using the official X API v2",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s -i accounts.json --dry-run
  %(prog)s -i accounts.json --report report.csv
  %(prog)s -i user_ids.json --field user_ids --max-per-minute 20
  %(prog)s -i accounts.json --resume-from jack --strict
        """
    )
    
    parser.add_argument(
        "-i", "--input",
        required=True,
        help="Path to JSON file containing usernames or user_ids"
    )
    
    parser.add_argument(
        "-f", "--field",
        choices=["usernames", "user_ids"],
        help="Field type to process (auto-detected if not specified)"
    )
    
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be followed without actually following"
    )
    
    parser.add_argument(
        "-r", "--report",
        help="Output path for results report (CSV or JSON based on extension)"
    )
    
    parser.add_argument(
        "--max-per-minute",
        type=int,
        default=30,
        help="Maximum follows per minute (default: 30)"
    )
    
    parser.add_argument(
        "--timeout",
        type=int,
        default=15,
        help="Request timeout in seconds (default: 15)"
    )
    
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level (default: INFO)"
    )
    
    parser.add_argument(
        "--resume-from",
        help="Resume processing from this username or user_id"
    )
    
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail fast on any error"
    )
    
    args = parser.parse_args()
    
    cli = XFollowerCLI()
    return cli.run(args)


if __name__ == "__main__":
    sys.exit(main())