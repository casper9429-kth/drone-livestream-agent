# 🚁 Surwera - Autonomous Drone Surveillance System

AI-powered security surveillance system with real-time drone video analysis using LiveKit and Google Gemini.

## Features

- 🎥 **RTMP Ingress**: Stream drone video via RTMP protocol with dynamic endpoint discovery
- 🤖 **AI Vision Analysis**: Real-time human intrusion detection using Google Gemini
- 📹 **Live Viewer**: Surwera-branded full-screen browser viewer with automatic agent dispatch
- � **Security Focus**: Detects unauthorized human presence in restricted areas
- ⚡ **Smart Rate Limiting**: Evenly distributed API calls (12 requests/min) to prevent quota exhaustion
- 💬 **Real-time Chat**: Analysis results displayed as overlay on video feed
- 🎨 **Professional UI**: Pure black theme with responsive design and glowing text overlays
- 🔄 **Single Agent Management**: Prevents duplicate agents with automatic room participant checking
- 📊 **RTMP Info Panel**: Dynamic endpoint display with copy-to-clipboard functionality

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment

Create a `.env` file with your credentials:

```bash
LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=your_api_key
LIVEKIT_API_SECRET=your_api_secret
GEMINI_API_KEY=your_gemini_api_key
```

### 3. Start the Viewer Server

```bash
python3 viewer_server.py
```

Open http://localhost:8080 in your browser to view the stream.

### 4. Start Streaming

The viewer will display the RTMP endpoint information. Use it to start your stream:

```bash
ffmpeg -re -stream_loop -1 -i drone_video.mp4 \
  -c:v libx264 -preset veryfast -tune zerolatency \
  -b:v 2000k -maxrate 2000k -bufsize 4000k -pix_fmt yuv420p -g 60 \
  -c:a aac -b:a 128k -ar 48000 \
  -f flv "rtmps://your-project.rtmp.livekit.cloud/x/YOUR_STREAM_KEY"
```

The agent will automatically dispatch when the first viewer connects.

## How It Works

1. **RTMP Ingress**: Drone video is streamed via RTMP to LiveKit Cloud
2. **Browser Viewer**: Open the web interface to view the live stream
3. **Agent Dispatch**: First viewer automatically dispatches the AI agent (single agent per room)
4. **Frame Capture**: Agent captures frames every 6 seconds from the video stream
5. **AI Analysis**: Gemini analyzes frames for human intrusion detection with rate limiting (12 req/min)
6. **Real-time Overlay**: Analysis results appear as glowing text overlay on the video feed
7. **Smart Management**: Prevents duplicate agents - only 1 agent per room regardless of viewer count

## Architecture

```
Drone/Camera → FFmpeg RTMP → LiveKit Ingress → Room (drone-livestream)
                                                      ↓
                                              Browser Viewer(s)
                                                      ↓
                                          Agent Auto-Dispatch (once)
                                                      ↓
                                    Frame Capture (6s intervals)
                                                      ↓
                              Gemini AI Analysis (rate limited: 12/min)
                                                      ↓
                                    LiveKit Chat → Video Overlay
```

## Key Components

### Viewer Server (`viewer_server.py`)
- HTTP server on port 8080
- Serves Surwera-branded viewer interface
- Generates LiveKit access tokens
- **Checks room participants** before dispatching agents (prevents duplicates)
- Dynamic RTMP endpoint fetching from LiveKit API
- RTMP info panel with copy-to-clipboard functionality

### Agent (`drone_agent.py`)
- Connects to LiveKit room as AI agent
- **Rate limited frame analysis**: 12 requests/min (evenly distributed every 5s)
- **Latest frame only**: Async lock ensures always analyzing most recent frame
- **Human intrusion detection**: Focused on unauthorized human presence
- Sends analysis via LiveKit chat to frontend
- Quota management: ~1,150 requests/day (within free tier)

### Viewer Interface (`viewer.html`)
- Full-screen video display with Surwera branding
- Pure black theme (#000) with blue accents (#4a9eff)
- **Transparent glowing text overlay**: Alert (red) or Clear (green)
- Responsive design for all screen sizes
- Toggle RTMP info panel with copy buttons
- Real-time chat integration for AI analysis display

## Files

- `drone_agent.py` - Main agent with AI vision analysis and rate limiting
- `viewer_server.py` - HTTP server for viewer, token generation, and agent dispatch
- `viewer.html` - Surwera-branded full-screen video viewer interface
- `.env` - Environment configuration (not committed)
- `requirements.txt` - Python dependencies
- `RATE_LIMITING.md` - Rate limiting implementation details
- `MULTIPLE_AGENTS_FIX.md` - Documentation on duplicate agent prevention

## AI Security Prompt

The agent uses a specialized security surveillance prompt:

**Focus:**
- Detect **human presence** in unauthorized or unusual locations
- Ignore infrastructure, buildings, equipment (not threats)
- Alert format: `⚠️ ALERT: [human activity and location]`
- Clear format: `✓ Clear: [brief description]`

**Output:** Single concise sentence for real-time monitoring

## Configuration

### Agent Settings (`drone_agent.py`)

```python
# Frame capture
FRAME_INTERVAL = 6.0  # Seconds between frame captures

# Gemini model
MODEL = "gemini-2.5-flash-lite"  # Fast model for real-time use

# Rate limiting (prevents quota exhaustion)
MAX_REQUESTS_PER_MINUTE = 12  # Evenly distributed
MIN_TIME_BETWEEN_REQUESTS = 5.0  # Seconds between API calls

# System prompt - customize for your security needs
SYSTEM_PROMPT = """You are a security surveillance AI..."""
```

### Rate Limiting

The system enforces even distribution of API calls:
- **12 requests per minute** (one every 5 seconds)
- **~1,150 requests per day** (within Gemini free tier: 1,500/day)
- **Prevents bursts** that trigger rate limits
- **Latest frame only** - no buffering or queue backlog

## Troubleshooting

### Multiple Agents Issue

**Problem:** Multiple agents accumulating in room, causing 2-5x quota usage

**Solution:** The system now checks room participants before dispatching:
```
✅ First viewer: Agent dispatched
✅ Refresh/new tab: "Agent already active, skipping"
```

**Verify:**
```bash
# Check only 1 agent is running
ps aux | grep drone_agent | grep -v grep
```

### Quota Exceeded Error

**Problem:** `⚠️ API quota exceeded - analysis paused`

**Causes:**
1. Invalid model name
2. Daily quota exceeded (>1,500 req/day)
3. Multiple agents running

**Solutions:**
1. Verify model: `gemini-2.5-flash-lite` or `gemini-1.5-flash`
2. Reduce rate: `MAX_REQUESTS_PER_MINUTE = 1` (for 24/7 operation)
3. Kill duplicate agents: `pkill -f drone_agent`

### RTMP Connection Issues

**Problem:** Video not appearing in viewer

**Check:**
1. RTMP ingress exists in LiveKit dashboard
2. Stream key is correct (check RTMP info panel in viewer)
3. FFmpeg is running without errors
4. Room name matches: `drone-livestream`

## Requirements

- Python 3.9+
- LiveKit Cloud account (free tier supported)
- Google Gemini API key (free tier: 1,500 requests/day)
- FFmpeg for video streaming
- Modern web browser (Chrome, Firefox, Safari)

## Performance

- **Frame Analysis:** Every 6 seconds (real-time monitoring)
- **API Rate:** 12 requests/min (evenly distributed)
- **Daily Quota:** ~1,150 requests (within free tier)
- **Latency:** <2 seconds from capture to overlay display
- **Concurrent Viewers:** Unlimited (single agent serves all)

## Development

### Repository
```bash
git clone https://github.com/casper9429-kth/drone-livestream-agent.git
cd drone-livestream-agent
```

### Environment Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Testing
```bash
# Terminal 1: Start viewer server
python3 viewer_server.py

# Terminal 2: Stream test video
ffmpeg -re -stream_loop -1 -i drone_video.mp4 ...

# Browser: Open http://localhost:8080
# Check: Agent dispatched, analysis overlay appears
```

## License

MIT

## Credits

Built with:
- [LiveKit](https://livekit.io/) - Real-time video infrastructure
- [Google Gemini](https://ai.google.dev/) - AI vision analysis
- [Surwera](https://surwera.com) - Security branding and design


ffmpeg -re -stream_loop -1 -i drone_video.mp4 -c:v libx264 -preset veryfast -tune zerolatency -b:v 2000k -maxrate 2000k -bufsize 4000k -pix_fmt yuv420p -g 60 -c:a aac -b:a 128k -ar 48000 -f flv "rtmps://dji-mini4-pro-4mof9tgk.rtmp.livekit.cloud/x/th3mpQHt7wie"