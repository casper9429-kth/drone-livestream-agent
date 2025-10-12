import asyncio
import logging
from pathlib import Path
from datetime import datetime

from livekit import rtc
from livekit.agents import AutoSubscribe, JobContext, WorkerOptions, cli
from PIL import Image

from dotenv import load_dotenv

# Load environment variables
load_dotenv()
# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("drone-agent")

# Frame capture settings
FRAMES_DIR = Path("frames")
FRAME_INTERVAL = 1.5  # seconds


async def process_video_frames(video_stream: rtc.VideoStream):
    """
    Process video frames from the stream and save them to disk.
    Keeps up with real-time stream by discarding intermediate frames.
    """
    FRAMES_DIR.mkdir(exist_ok=True)
    logger.info(f"📸 Starting frame capture to {FRAMES_DIR.absolute()}")
    
    # Fixed filename that will be overwritten
    filename = "current_frame.jpg"
    filepath = FRAMES_DIR / filename
    
    frame_count = 0
    last_save_time = 0
    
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
        
        # Convert RGBA to RGB and save as JPEG (overwrites previous)
        rgb_image = pil_image.convert("RGB")
        rgb_image.save(filepath, "JPEG", quality=85)
        
        logger.info(f"💾 Updated frame (#{frame_count})")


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
        await process_video_frames(video_stream)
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
