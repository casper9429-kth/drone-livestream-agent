import asyncio
import logging
import os
import itertools
from pathlib import Path

from livekit import rtc
from livekit.agents import AutoSubscribe, JobContext, WorkerOptions, cli
from PIL import Image
from google import genai

from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("drone-agent")

# Frame capture settings
FRAMES_DIR = Path("frames")
FRAME_INTERVAL = 6.0  # seconds - capture frames frequently

# Gemini configuration
MODEL = "gemini-2.5-flash-lite"  # FASTEST model - optimized for speed (separate quota pool)
# MODEL = "gemini-2.5-pro"
# MODEL = "gemini-2.5-flash"

# Rate limiting for Gemini API
MAX_REQUESTS_PER_MINUTE = 12  # Conservative rate for stability
MIN_TIME_BETWEEN_REQUESTS = 60.0 / MAX_REQUESTS_PER_MINUTE  # 5 seconds between requests

# Initialize Gemini clients with load balancing
api_keys = [
    os.environ.get("GOOGLE_API_KEY1"),
    os.environ.get("GOOGLE_API_KEY2"),
    os.environ.get("GOOGLE_API_KEY3"),
    os.environ.get("GOOGLE_API_KEY4"),
]

# Filter out None values and add fallback
valid_api_keys = [k for k in api_keys if k]
if not valid_api_keys:
    fallback = os.environ.get("GEMINI_API_KEY")
    if fallback:
        valid_api_keys.append(fallback)
    else:
        logger.warning("⚠️ No Google API keys found in environment variables!")

# Create a pool of clients
gemini_clients = [
    genai.Client(
        http_options={"api_version": "v1alpha"},
        api_key=key,
    ) for key in valid_api_keys
]

# Create a cycle iterator for round-robin distribution
client_cycle = itertools.cycle(gemini_clients) if gemini_clients else None

# System prompt for drone video analysis
# System prompt for Gemini vision analysis
SYSTEM_PROMPT = """You are a security surveillance AI monitoring a live drone video feed.
Your PRIMARY job is to detect HUMAN PRESENCE in unauthorized or unusual locations.

Respond in ONE SHORT SENTENCE using this format:
- If you see PEOPLE/HUMANS in areas where they shouldn't be: "⚠️ ALERT: [describe the human activity and location]"
- If you see people in normal/expected locations OR no people at all: "✓ Clear: [brief description]"

IMPORTANT: 
- Old infrastructure, abandoned buildings, equipment, or empty areas are NORMAL - do not alert on these
- ONLY alert if you detect actual HUMAN PRESENCE in suspicious, restricted, or unusual areas
- Focus on: unauthorized persons, people in dangerous zones, trespassers, unusual human movements"""


async def analyze_frame_with_gemini(pil_image: Image.Image) -> str:
    """
    Analyze a frame using Gemini vision API.
    Returns the analysis text.
    """
    try:
        if not client_cycle:
            return "Error: No API keys configured"

        # Select next client for load balancing
        client = next(client_cycle)

        # Create prompt combining system instructions and user request
        prompt = f"{SYSTEM_PROMPT}\n\nAnalyze this drone footage frame and provide your observations:"
        
        # Generate content with Gemini using PIL Image directly
        response = await asyncio.to_thread(
            client.models.generate_content,
            model=MODEL,
            contents=[prompt, pil_image]
        )
        
        # Extract the text from response
        if response and response.text:
            return response.text.strip()
        else:
            return "No analysis available"
    
    except Exception as e:
        error_msg = str(e)
        
        # Check if it's a quota error
        if "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg:
            if "quota" in error_msg.lower():
                logger.warning(f"⚠️ Gemini API quota exceeded. Pausing analysis.")
                return "⚠️ API quota exceeded - analysis paused"
        
        logger.error(f"❌ Gemini analysis error: {e}")
        return f"Error: {str(e)}"


async def process_video_frames(video_stream: rtc.VideoStream, room: rtc.Room):
    """
    Process video frames from the stream and save them to disk.
    Keeps up with real-time stream by discarding intermediate frames.
    Analyzes frames with Gemini AI in parallel - always using the LATEST frame.
    Sends analysis results to frontend via LiveKit chat.
    """
    FRAMES_DIR.mkdir(exist_ok=True)
    logger.info(f"📸 Starting frame capture to {FRAMES_DIR.absolute()}")
    logger.info(f"🤖 Gemini AI vision analysis enabled (parallel processing - latest frame only)")
    logger.info(f"⏱️ Rate limiting: {MAX_REQUESTS_PER_MINUTE} requests/min (1 every {MIN_TIME_BETWEEN_REQUESTS:.1f}s)")
    logger.info(f"💬 Chat enabled - analysis will be sent to frontend")
    
    # Fixed filename that will be overwritten
    filename = "current_frame.jpg"
    filepath = FRAMES_DIR / filename
    
    frame_count = 0
    last_save_time = 0
    
    # Shared state for latest frame (no queue - always use latest)
    latest_frame = {"num": 0, "image": None, "pending": False}
    latest_frame_lock = asyncio.Lock()
    
    # Rate limiting state
    last_api_call_time = 0
    
    # Background task for AI analysis with rate limiting
    async def analyze_frames():
        """Background task that continuously analyzes the LATEST frame with rate limiting"""
        nonlocal last_api_call_time
        
        while True:
            try:
                # Wait a bit before checking for new frame
                await asyncio.sleep(0.1)
                
                # Check if there's a new frame to analyze
                async with latest_frame_lock:
                    if latest_frame["image"] is None or not latest_frame["pending"]:
                        continue
                    
                    # Get the latest frame and mark as being processed
                    frame_num = latest_frame["num"]
                    rgb_image = latest_frame["image"]
                    latest_frame["pending"] = False
                
                # Rate limiting: Ensure minimum time between API calls
                current_time = asyncio.get_event_loop().time()
                time_since_last_call = current_time - last_api_call_time
                
                if time_since_last_call < MIN_TIME_BETWEEN_REQUESTS:
                    wait_time = MIN_TIME_BETWEEN_REQUESTS - time_since_last_call
                    logger.info(f"⏱️ Rate limiting: waiting {wait_time:.1f}s before next API call")
                    await asyncio.sleep(wait_time)
                
                # Update last API call time
                last_api_call_time = asyncio.get_event_loop().time()
                
                # Analyze the frame (outside the lock so capture can continue)
                logger.info(f"🔍 Analyzing latest frame #{frame_num}... (rate: {MAX_REQUESTS_PER_MINUTE} req/min)")
                analysis = await analyze_frame_with_gemini(rgb_image)
                logger.info(f"🎯 VISION ANALYSIS (Frame #{frame_num}):\n{analysis}\n{'='*60}")
                
                # Send analysis to frontend via LiveKit chat
                try:
                    await room.local_participant.publish_data(
                        analysis.encode('utf-8'),
                        reliable=True,
                        destination_identities=[]  # Broadcast to all participants
                    )
                    logger.info(f"💬 Analysis sent to frontend")
                except Exception as chat_error:
                    logger.error(f"❌ Failed to send chat message: {chat_error}")
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"❌ Analysis task error: {e}")
    
    # Start the background analysis task
    analysis_task = asyncio.create_task(analyze_frames())
    
    try:
        async for event in video_stream:
            current_time = asyncio.get_event_loop().time()
            
            # Only process frames at the specified interval to keep up with real-time
            if current_time - last_save_time < FRAME_INTERVAL:
                continue  # Skip this frame to keep up with stream
            
            frame_count += 1
            last_save_time = current_time
            
            # Get the video frame
            frame = event.frame
            
            # Convert to PIL Image
            img = frame.convert(rtc.VideoBufferType.RGBA)
            pil_image = Image.frombytes(
                "RGBA",
                (img.width, img.height),
                img.data
            )
            
            # Convert RGBA to RGB
            rgb_image = pil_image.convert("RGB")
            
            # Save frame as JPEG (overwrites previous) - fast operation
            rgb_image.save(filepath, "JPEG", quality=85)
            logger.info(f"💾 Frame #{frame_count} captured")
            
            # Update latest frame (replaces any previous unanalyzed frame)
            async with latest_frame_lock:
                latest_frame["num"] = frame_count
                latest_frame["image"] = rgb_image
                latest_frame["pending"] = True
    
    finally:
        # Clean up the analysis task
        analysis_task.cancel()
        try:
            await analysis_task
        except asyncio.CancelledError:
            pass


async def entrypoint(ctx: JobContext):
    """
    Main entrypoint for the drone agent.
    """
    logger.info(f"🚁 Drone Agent dispatched to room: {ctx.room.name}")
    
    # Connect to the room
    await ctx.connect(auto_subscribe=AutoSubscribe.VIDEO_ONLY)
    
    # Log all participants
    logger.info(f"✅ Connected to room: {ctx.room.name}")
    for participant in ctx.room.remote_participants.values():
        logger.info(f"   👤 Participant: {participant.identity}")
        logger.info(f"      Track publications: {len(participant.track_publications)}")
        for pub in participant.track_publications.values():
            logger.info(f"      - {pub.kind} track: subscribed={pub.subscribed}, track={pub.track is not None}")
    
    # Find or wait for the video track from the RTMP ingress
    video_track = None
    
    # First, check existing tracks
    for participant in ctx.room.remote_participants.values():
        for publication in participant.track_publications.values():
            if publication.kind == rtc.TrackKind.KIND_VIDEO:
                if publication.track:
                    video_track = publication.track
                    logger.info(f"🎯 Found existing video track from {participant.identity}")
                    break
                else:
                    # Track exists but not yet received, wait for it
                    logger.info(f"⏳ Video track published by {participant.identity}, waiting for track data...")
        if video_track:
            break
    
    # If no track yet, wait for track_subscribed event
    if not video_track:
        logger.info("⏳ No video track available yet, waiting for RTMP stream...")
        
        # Create a future to wait for the track
        track_future = asyncio.Future()
        
        @ctx.room.on("track_subscribed")
        def on_track_subscribed(track: rtc.Track, publication: rtc.TrackPublication, participant: rtc.RemoteParticipant):
            if track.kind == rtc.TrackKind.KIND_VIDEO and not track_future.done():
                logger.info(f"🎯 Video track subscribed from {participant.identity}")
                track_future.set_result(track)
        
        # Wait for the track with a timeout
        try:
            video_track = await asyncio.wait_for(track_future, timeout=30.0)
        except asyncio.TimeoutError:
            logger.error("❌ Timeout waiting for video track after 30 seconds")
            return
    
    # Start processing frames
    logger.info("✅ Agent is active and monitoring the room...")
    if video_track:
        video_stream = rtc.VideoStream(video_track)
        await process_video_frames(video_stream, ctx.room)
    else:
        logger.error("❌ No video track found")
        await asyncio.sleep(float('inf'))


if __name__ == "__main__":
    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            agent_name="drone-agent",  # This must match the agent_name used in dispatch
        )
    )
