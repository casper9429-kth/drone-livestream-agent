#!/usr/bin/env python3
"""
A simple HTTP server to serve a LiveKit video viewer page and generate access tokens.
This server is designed to be a minimal, "keep it simple" implementation.
"""

import os
import json
import asyncio
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse
from dotenv import load_dotenv
from livekit import api
from livekit.api import LiveKitAPI
from livekit.protocol.ingress import ListIngressRequest

# Load environment variables from a .env file if it exists
load_dotenv()

# --- LiveKit Configuration ---
# Load from environment or use sensible defaults.
# Ensure you have LIVEKIT_API_KEY and LIVEKIT_API_SECRET set in your .env file or environment.
LIVEKIT_URL = os.getenv("LIVEKIT_URL", "wss://dji-mini4-pro-4mof9tgk.livekit.cloud")
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET")
ROOM_NAME = "drone-livestream"
SERVER_PORT = 8080

# Cache for RTMP ingress info
_rtmp_cache = None

def fetch_rtmp_info_sync():
    """Synchronous wrapper to fetch RTMP info from LiveKit."""
    global _rtmp_cache
    
    # Check cache
    if _rtmp_cache:
        return _rtmp_cache
    
    print("🔍 Fetching RTMP ingress from LiveKit...")
    
    async def get_ingress_info():
        # Create LiveKitAPI inside async context
        lkapi = LiveKitAPI(LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET)
        
        try:
            # Create the request object
            request = ListIngressRequest(room_name=ROOM_NAME)
            response = await lkapi.ingress.list_ingress(request)
            ingress_list = response.items
            print(f"📡 Found {len(ingress_list)} ingress(es)")
            
            # Find RTMP ingress for our room
            for ingress in ingress_list:
                print(f"  - Ingress: {ingress.ingress_id}, Room: {ingress.room_name}, Type: {ingress.input_type}")
                if ingress.input_type == 0:  # 0 = RTMP_INPUT
                    return {
                        'rtmpUrl': ingress.url,
                        'streamKey': ingress.stream_key,
                        'roomName': ROOM_NAME,
                        'ingressId': ingress.ingress_id
                    }
            
            # No matching ingress found
            print(f"⚠️ No RTMP ingress found for room '{ROOM_NAME}'")
            return None
        except Exception as e:
            print(f"❌ Error in get_ingress_info: {e}")
            raise
        finally:
            # Close the session
            await lkapi.aclose()
    
    # Run async function with proper event loop
    try:
        result = asyncio.run(get_ingress_info())
        
        if result:
            _rtmp_cache = result
            print(f"✅ RTMP Ingress found and cached: {result['ingressId']}")
        return result
    except Exception as e:
        print(f"❌ Error running async: {e}")
        import traceback
        traceback.print_exc()
        raise

class ViewerServerHandler(SimpleHTTPRequestHandler):
    """A handler for our simple server."""

    def __init__(self, *args, **kwargs):
        # Serve files from the same directory as the script
        super().__init__(*args, directory=os.path.dirname(os.path.abspath(__file__)), **kwargs)

    def do_GET(self):
        """Handle GET requests."""
        parsed_path = urlparse(self.path)

        if parsed_path.path == '/token':
            self.generate_token()
        elif parsed_path.path == '/rtmp-info':
            self.send_rtmp_info()
        elif parsed_path.path == '/':
            # Serve the viewer.html file by default
            self.path = '/viewer.html'
            super().do_GET()
        else:
            # For any other path, let the default handler try to serve it
            super().do_GET()
    
    def send_rtmp_info(self):
        """Send RTMP connection information fetched from LiveKit."""
        try:
            result = fetch_rtmp_info_sync()
            
            if result:
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(json.dumps(result).encode('utf-8'))
            else:
                # No ingress found
                error_msg = {
                    'error': 'No RTMP ingress found for this room. Please create one in LiveKit dashboard.',
                    'roomName': ROOM_NAME
                }
                self.send_response(200)  # Send 200 so frontend can display error
                self.send_header('Content-Type', 'application/json')
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(json.dumps(error_msg).encode('utf-8'))
                print(f"⚠️ No RTMP ingress configured for room: {ROOM_NAME}")
                
        except Exception as e:
            print(f"❌ Error fetching RTMP info: {e}")
            import traceback
            traceback.print_exc()
            error_msg = {'error': f'Failed to fetch RTMP info: {str(e)}', 'roomName': ROOM_NAME}
            self.send_response(200)  # Send 200 so frontend can display error
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps(error_msg).encode('utf-8'))

    def generate_token(self):
        """Generates a LiveKit access token for a viewer and dispatches agent."""
        if not LIVEKIT_API_KEY or not LIVEKIT_API_SECRET:
            self.send_error(500, "Server misconfiguration: LiveKit API key or secret is not set.")
            print("❌ Error: LIVEKIT_API_KEY or LIVEKIT_API_SECRET is not set in your environment.")
            return

        try:
            # Create a token for a viewer with a random identity
            identity = f'viewer-{os.urandom(4).hex()}'
            
            token = api.AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET) \
                .with_identity(identity) \
                .with_name(f"Simple Viewer") \
                .with_grants(api.VideoGrants(
                    room_join=True,
                    room=ROOM_NAME,
                    can_publish=False,      # Viewers can't publish
                    can_subscribe=True,     # Viewers can subscribe
                    can_publish_data=False,
                ))

            jwt_token = token.to_jwt()
            
            # Dispatch the agent to the room in a background thread
            import threading
            threading.Thread(target=self._dispatch_agent_sync, daemon=True).start()

            # Prepare and send the JSON response
            response_data = {
                'token': jwt_token,
                'url': LIVEKIT_URL,
                'room': ROOM_NAME,
                'identity': identity
            }
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps(response_data).encode('utf-8'))
            print(f"✅ Generated token for viewer: {identity} (dispatching agent...)")

        except Exception as e:
            print(f"❌ Error generating token: {e}")
            self.send_error(500, f"Error generating token: {e}")
    
    def _dispatch_agent_sync(self):
        """Synchronous wrapper to dispatch the agent"""
        import asyncio
        asyncio.run(self._dispatch_agent())
    
    async def _dispatch_agent(self):
        """Dispatch the drone agent to the room only if not already present"""
        try:
            lk_api = api.LiveKitAPI(
                url=LIVEKIT_URL,
                api_key=LIVEKIT_API_KEY,
                api_secret=LIVEKIT_API_SECRET
            )
            
            # Check if agent already exists in the room
            try:
                room_info = await lk_api.room.list_participants(
                    api.ListParticipantsRequest(room=ROOM_NAME)
                )
                
                print(f"   🔍 Checking room participants: {len(room_info.participants)} found")
                
                # Look for existing agent participant
                for participant in room_info.participants:
                    print(f"      - Participant: identity='{participant.identity}', name='{participant.name}', kind={participant.kind}")
                    
                    # Check if participant is an agent (by kind or identity pattern)
                    if participant.kind == api.ParticipantInfo.Kind.AGENT:
                        print(f"   ℹ️  Agent '{participant.identity}' already active (by kind), skipping dispatch")
                        await lk_api.aclose()
                        return
                    
                    if "agent" in participant.identity.lower() or "drone-agent" in participant.identity:
                        print(f"   ℹ️  Agent '{participant.identity}' already active (by identity), skipping dispatch")
                        await lk_api.aclose()
                        return
                
                print(f"   ✓ No agent found in room, proceeding with dispatch")
                        
            except Exception as list_error:
                print(f"   ⚠️  Could not list participants: {list_error}")
                # Continue with dispatch if we can't check (fail-safe)
            
            # No agent found, dispatch new one
            request = api.CreateAgentDispatchRequest(
                room=ROOM_NAME,
                agent_name="drone-agent",
                metadata='{"source": "viewer"}',
            )
            
            await lk_api.agent_dispatch.create_dispatch(request)
            print(f"   🤖 Agent 'drone-agent' dispatched to room: {ROOM_NAME}")
            await lk_api.aclose()
            
        except Exception as e:
            print(f"   ⚠️  Failed to dispatch agent: {e}")

def run_server():
    """Starts the HTTP server."""
    server_address = ('', SERVER_PORT)
    httpd = HTTPServer(server_address, ViewerServerHandler)

    print(f"""
🚀 Simple LiveKit Viewer Server Started!
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📺 Viewer URL: http://localhost:{SERVER_PORT}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Press Ctrl+C to stop the server.
""")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Server stopped.")
        httpd.shutdown()

if __name__ == '__main__':
    run_server()
