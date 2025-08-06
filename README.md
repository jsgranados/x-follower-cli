# X Follower CLI

A production-ready Python CLI tool to follow Twitter/X accounts from a JSON list using the official X API v2 with OAuth 1.0a authentication.

## Features

- Follow accounts by usernames or user IDs from JSON input
- Automatic username resolution to user IDs
- Rate limiting and retry logic with exponential backoff
- Dry-run mode for testing
- Comprehensive error handling
- CSV/JSON reporting of results
- Resume functionality for large lists
- Strict mode for fail-fast behavior

## Prerequisites

### API Access Requirements

You need:
- **X API v2 access** (Free, Basic, or Pro tier)
- **OAuth 1.0a credentials** (API Key, API Secret, Access Token, Access Token Secret)
- **Write permissions** for following users (may require elevated access)

### Required Scopes

Your X app needs the following OAuth 1.0a permissions:
- **Read**: To get user information
- **Write**: To follow users

**Note**: Following users requires write access, which may need a paid API plan depending on current X API policies.

## Installation

1. Clone or download this repository:
```bash
git clone <repository-url>
cd x-follower-cli
```

2. Create and activate a Python virtual environment:
```bash
# Create virtual environment
python3 -m venv venv

# Activate virtual environment
# On macOS/Linux:
source venv/bin/activate

# On Windows:
# venv\Scripts\activate
```

3. Install Python dependencies:
```bash
pip install -r requirements.txt
```

4. Verify installation:
```bash
python follow_x_accounts.py --help
```

5. Make the script executable (optional):
```bash
chmod +x follow_x_accounts.py
```

## Authentication Setup

Set the following environment variables with your X API credentials:

```bash
export X_API_KEY="your_api_key_here"
export X_API_SECRET="your_api_secret_here"
export X_ACCESS_TOKEN="your_access_token_here"
export X_ACCESS_TOKEN_SECRET="your_access_token_secret_here"
```

### Getting X API Credentials

1. Go to [developer.x.com](https://developer.x.com/)
2. Create a new app or use an existing one
3. Generate API keys and access tokens
4. Ensure your app has write permissions

## Usage

### Input File Format

Create a JSON file with one of these formats:

**For usernames:**
```json
{
  "usernames": ["jack", "TwitterDev", "example_user"]
}
```

**For user IDs:**
```json
{
  "user_ids": ["12", "2244994945", "44196397"]
}
```

### Command Line Options

```
python follow_x_accounts.py [OPTIONS]

Required:
  -i, --input PATH          Path to JSON file containing usernames or user_ids

Optional:
  -f, --field {usernames|user_ids}
                           Field type to process (auto-detected if not specified)
  --dry-run                Show what would be followed without actually following
  -r, --report PATH        Output path for results report (CSV or JSON based on extension)
  --max-per-minute INT     Maximum follows per minute (default: 30)
  --timeout INT            Request timeout in seconds (default: 15)
  --log-level {DEBUG|INFO|WARNING|ERROR}
                           Logging level (default: INFO)
  --resume-from TEXT       Resume processing from this username or user_id
  --strict                 Fail fast on any error
```

### Examples

**Basic usage with dry-run:**
```bash
export X_API_KEY="..."
export X_API_SECRET="..."
export X_ACCESS_TOKEN="..."
export X_ACCESS_TOKEN_SECRET="..."

python follow_x_accounts.py -i accounts.json --dry-run
```

**Follow accounts with CSV report:**
```bash
python follow_x_accounts.py -i accounts.json --report results.csv
```

**Follow user IDs with custom rate limit:**
```bash
python follow_x_accounts.py -i user_ids.json --field user_ids --max-per-minute 20
```

**Resume from a specific user:**
```bash
python follow_x_accounts.py -i accounts.json --resume-from jack --report results.csv
```

**Strict mode (fail on first error):**
```bash
python follow_x_accounts.py -i accounts.json --strict
```

## Rate Limits

The tool implements conservative rate limiting by default:

- **Username resolution**: 300 requests per 15 minutes (API limit)
- **Following**: 30 follows per minute (default, adjustable)
- **Automatic retry** with exponential backoff on rate limit errors

### X API Rate Limits (as of 2024)

- `GET /2/users/by`: 300 requests per 15 minutes
- `POST /2/users/{id}/following`: Varies by plan (typically 300 per 15 minutes)

## Error Handling

The tool handles various error scenarios:

### Common Errors and Solutions

| Error | Possible Causes | Solutions |
|-------|----------------|-----------|
| `401 Unauthorized` | Invalid credentials | Check API keys and tokens |
| `403 Forbidden` | Insufficient permissions | Verify app has write access, check API plan |
| `404 Not Found` | User doesn't exist | Check username spelling |
| `429 Rate Limited` | Too many requests | Tool retries automatically, consider lower `--max-per-minute` |

### API Permission Issues

If you get 403 errors:
1. Verify your app has **write permissions**
2. Check if your API plan supports following users
3. Ensure you're not trying to follow protected accounts without approval

## Output and Reporting

### Console Output

The tool provides detailed logging including:
- Authentication status
- Progress updates
- Error messages
- Final summary with statistics

### Report Files

When using `--report`, the tool generates detailed reports:

**CSV format** (default):
- `input`: Original username/user_id from input file
- `resolved_username`: Resolved username (if available)
- `resolved_user_id`: Resolved user ID
- `result`: `followed`, `pending`, `not_found`, `error`, etc.
- `http_status`: HTTP response code
- `error_message`: Error details (if any)

**JSON format** (if file ends with `.json`):
Same fields as CSV but in JSON array format.

### Result Types

- `followed`: Successfully followed the user
- `pending`: Follow request sent (for protected accounts)
- `already_following`: Already following this user
- `not_found`: Username/user_id doesn't exist
- `error`: API error or other failure
- `dry_run`: Dry-run mode (no action taken)

## Troubleshooting

### Authentication Issues

**Problem**: `Missing required environment variables`
- **Solution**: Set all four environment variables (API key, secret, access token, access token secret)

**Problem**: `401 Unauthorized`
- **Solution**: Verify credentials are correct and active

### Permission Issues

**Problem**: `403 Forbidden - check API permissions/plan`
- **Solution**: 
  1. Verify your app has write permissions
  2. Check if your API plan supports following users
  3. Some actions require elevated API access

### Rate Limiting

**Problem**: `Rate limit exceeded`
- **Solution**: Tool retries automatically, but you can:
  1. Lower `--max-per-minute` value
  2. Wait and resume with `--resume-from`

### Large Lists

For following many accounts:
1. Use `--dry-run` first to validate
2. Use `--report` to track progress
3. Use `--resume-from` if interrupted
4. Consider processing in batches

## Development and Testing

### Running Tests

If tests are included:
```bash
python -m pytest tests/ -v
```

### Code Style

The code follows PEP 8 and includes:
- Type hints
- Comprehensive docstrings
- Error handling
- Logging

Check with:
```bash
flake8 follow_x_accounts.py
mypy follow_x_accounts.py
```

## Limitations

1. **API Costs**: Following users may incur API costs depending on your plan
2. **Rate Limits**: Subject to X API rate limits
3. **Protected Accounts**: Follows to protected accounts require approval
4. **Write Access**: Requires elevated API access for write operations

## Security Notes

- Never commit API credentials to version control
- Use environment variables for credentials
- The tool doesn't log sensitive information
- Consider using a dedicated X app for automation

## License

This tool is provided as-is for educational and legitimate use cases. Ensure compliance with X's Terms of Service and API Terms of Use.