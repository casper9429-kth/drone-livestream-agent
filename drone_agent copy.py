#!/usr/bin/env python3
"""
Simple Drone Vision Agent - Gets video frames from LiveKit room and analyzes with Gemini
"""

import os
import logging
import asyncio
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
from livekit import rtc
from livekit.agents import JobContext, WorkerOptions, cli

# Load environment variables
load_dotenv()

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("drone-agent")

# Create frames directory
FRAMES_DIR = Path("frames")
FRAMES_DIR.mkdir(exist_ok=True)


async def entrypoint(ctx: JobContext):
    """Agent entry point - automatically dispatched when room is created"""
    logger.info(f"🚁 Drone Agent dispatched to room: {ctx.room.name}")
    
    # Connect to the room
    await ctx.connect()
    logger.info(f"✅ Connected to room: {ctx.room.name}")
    
    # Check if there are any publishers (RTMP stream)
    has_publisher = False
    for participant in ctx.room.remote_participants.values():
        logger.info(f"   � Participant: {participant.identity}")
        # Check if participant has video tracks
        for track_pub in participant.track_publications.values():
            if track_pub.kind == "video":
                has_publisher = True
                logger.info(f"   � Found video publisher: {participant.identity}")
    
    if not has_publisher:
        logger.info("⏳ No video publisher yet, waiting for RTMP stream...")
    else:
        logger.info("🎯 Video publisher detected, agent is ready!")
    
    # Keep the agent running
    logger.info("✅ Agent is active and monitoring the room...")


if __name__ == "__main__":
    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            api_key=os.getenv("LIVEKIT_API_KEY"),
            api_secret=os.getenv("LIVEKIT_API_SECRET"),
            ws_url=os.getenv("LIVEKIT_URL"),
            agent_name="drone-agent",  # Register with this name for dispatch from viewer
        )
    )
