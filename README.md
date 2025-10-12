# 🚁 Drone Livestream Agent

AI-powered drone video analysis system using LiveKit and Google Gemini.

## Features

- 🎥 **RTMP Ingress**: Stream drone video via RTMP protocol
- 🤖 **AI Vision Analysis**: Real-time frame analysis using Google Gemini 2.5 Flash
- 📹 **Live Viewer**: Browser-based video viewer with automatic agent dispatch
- 🖼️ **Frame Capture**: Saves frames every 1.5 seconds for analysis
- ⚡ **Real-time Processing**: Keeps up with live stream by discarding intermediate frames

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

### 4. Start the Agent

```bash
python3 drone_agent.py dev
```

The agent will automatically dispatch when you open the viewer.

### 5. Stream Drone Video

#### Option A: Stream from webcam
```bash
ffmpeg -f avfoundation -framerate 30 -video_size 1280x720 -i "0:0" \
  -c:v libx264 -preset veryfast -tune zerolatency \
  -b:v 2000k -maxrate 2000k -bufsize 4000k -pix_fmt yuv420p -g 60 \
  -c:a aac -b:a 128k -ar 48000 \
  -f flv "rtmps://your-project.rtmp.livekit.cloud/x/YOUR_INGRESS_TOKEN"
```

#### Option B: Stream from video file
```bash
ffmpeg -re -stream_loop -1 -i drone_video.mp4 \
  -c:v libx264 -preset veryfast -tune zerolatency \
  -b:v 2000k -maxrate 2000k -bufsize 4000k -pix_fmt yuv420p -g 60 \
  -c:a aac -b:a 128k -ar 48000 \
  -f flv "rtmps://your-project.rtmp.livekit.cloud/x/YOUR_INGRESS_TOKEN"
```

## How It Works

1. **RTMP Ingress**: Drone video is streamed via RTMP to LiveKit
2. **Agent Dispatch**: When viewer connects, agent is automatically dispatched to the room
3. **Frame Capture**: Agent captures frames every 1.5 seconds from the video stream
4. **AI Analysis**: Each frame is analyzed by Google Gemini 2.5 Flash with custom prompt
5. **Terminal Output**: Analysis results are logged to the terminal in real-time

## Architecture

```
Drone/Camera → FFmpeg → RTMP Ingress → LiveKit Room
                                            ↓
                                    Browser Viewer
                                            ↓
                                   Agent Dispatch
                                            ↓
                              Gemini AI Analysis → Terminal
```

## Files

- `drone_agent.py` - Main agent with vision analysis
- `viewer_server.py` - HTTP server for viewer and agent dispatch
- `viewer.html` - Browser-based video viewer
- `.env` - Environment configuration (not committed)
- `requirements.txt` - Python dependencies

## Gemini Vision Prompt

The agent uses a custom system prompt focused on:
- Scene overview (urban, rural, terrain)
- Object identification (buildings, vehicles, people)
- Movement and activity detection
- Safety hazards and obstacles
- Flight context (altitude, visibility)

Responses are kept brief (2-3 sentences) for real-time use.

## Configuration

Edit `drone_agent.py` to customize:

```python
FRAME_INTERVAL = 1.5  # Seconds between frame analysis
MODEL = "models/gemini-2.5-flash-native-audio-preview-09-2025"
SYSTEM_PROMPT = "..."  # Customize the AI prompt
```

## Requirements

- Python 3.9+
- LiveKit Cloud account
- Google Gemini API key
- FFmpeg for video streaming

## License

MIT