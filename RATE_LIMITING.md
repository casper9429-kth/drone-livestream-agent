# Gemini API Rate Limiting Implementation

## Overview
Implemented robust rate limiting for Gemini API calls to ensure even distribution of requests over time, preventing bursts and quota exhaustion.

## Configuration

### Rate Limits
- **Max Requests:** 15 per minute
- **Min Time Between Requests:** 4.0 seconds (60s / 15 requests)
- **Frame Capture Interval:** 6.0 seconds

### Constants
```python
MAX_REQUESTS_PER_MINUTE = 15
MIN_TIME_BETWEEN_REQUESTS = 60.0 / MAX_REQUESTS_PER_MINUTE  # 4 seconds
FRAME_INTERVAL = 6.0  # seconds
```

## How It Works

### 1. Frame Capture
- Frames are captured every **6 seconds** from the video stream
- Each frame is stored in the `latest_frame` state
- Frames are marked as `pending` when ready for analysis

### 2. Rate Limiting Logic
```python
# Before each API call:
1. Check time since last API call
2. If less than MIN_TIME_BETWEEN_REQUESTS (4s):
   - Calculate wait_time
   - Log rate limiting message
   - Wait before making API call
3. Update last_api_call_time
4. Make Gemini API call
```

### 3. Benefits
- **Even Distribution:** API calls are spaced exactly 4 seconds apart
- **No Bursts:** Prevents multiple requests happening in quick succession
- **Predictable Usage:** 15 requests per minute = 900 requests per hour max
- **Latest Frame Only:** Always analyzes the most recent frame (no buffering)
- **Non-blocking:** Frame capture continues while waiting for rate limit

## Example Timeline

```
Time    Action
----    ------
00:00   Frame #1 captured
00:04   Frame #1 analyzed (API call)
00:06   Frame #2 captured
00:08   Frame #2 analyzed (API call) - waited 2s for rate limit
00:12   Frame #3 captured
00:12   Frame #3 analyzed (API call) - no wait needed (4s passed)
00:18   Frame #4 captured
00:18   Frame #4 analyzed (API call) - waited 2s for rate limit
```

## Logging

### Startup
```
⏱️ Rate limiting: 15 requests/min (1 every 4.0s)
```

### During Operation
```
⏱️ Rate limiting: waiting 2.3s before next API call
🔍 Analyzing latest frame #42... (rate: 15 req/min)
```

## Free Tier Compliance

### Gemini 2.0 Flash Lite Limits
- **Rate Limit:** 15 requests per minute ✅
- **Daily Quota:** 1,500 requests per day

### Usage Calculation
- **Per Minute:** 15 requests (at limit)
- **Per Hour:** 900 requests (60 min × 15 req/min)
- **Per Day:** 1,440 requests (if running continuously)
- **Safety Margin:** ~60 requests below daily quota

## Implementation Details

### State Management
```python
last_api_call_time = 0  # Tracks last API call timestamp
```

### Rate Limiting Code
```python
current_time = asyncio.get_event_loop().time()
time_since_last_call = current_time - last_api_call_time

if time_since_last_call < MIN_TIME_BETWEEN_REQUESTS:
    wait_time = MIN_TIME_BETWEEN_REQUESTS - time_since_last_call
    logger.info(f"⏱️ Rate limiting: waiting {wait_time:.1f}s before next API call")
    await asyncio.sleep(wait_time)

last_api_call_time = asyncio.get_event_loop().time()
```

## Testing

To verify rate limiting is working:

1. Start the agent
2. Watch for rate limiting log messages
3. Check that API calls are spaced 4+ seconds apart
4. Confirm no "429 RESOURCE_EXHAUSTED" errors

## Adjusting Limits

To change the rate limit:

```python
# For more aggressive usage (e.g., paid tier with 60 req/min)
MAX_REQUESTS_PER_MINUTE = 60
MIN_TIME_BETWEEN_REQUESTS = 60.0 / MAX_REQUESTS_PER_MINUTE  # 1 second

# For more conservative usage
MAX_REQUESTS_PER_MINUTE = 10
MIN_TIME_BETWEEN_REQUESTS = 60.0 / MAX_REQUESTS_PER_MINUTE  # 6 seconds
```

## Summary

✅ **Even distribution** of API calls over time
✅ **No burst requests** that could trigger rate limits
✅ **Predictable usage** within free tier quotas
✅ **Non-blocking** frame capture
✅ **Latest frame priority** ensures real-time monitoring
✅ **Detailed logging** for monitoring and debugging
