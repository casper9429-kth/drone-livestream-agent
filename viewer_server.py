#!/usr/bin/env python3
"""
A simple HTTP server to serve a LiveKit video viewer page and generate access tokens.
This server is designed to be a minimal, "keep it simple" implementation.
"""

import os
import json
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse
from dotenv import load_dotenv
from livekit import api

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
        elif parsed_path.path == '/':
            # Serve the viewer.html file by default
            self.path = '/viewer.html'
            super().do_GET()
        else:
            # For any other path, let the default handler try to serve it
            super().do_GET()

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
        """Dispatch the drone agent to the room"""
        try:
            lk_api = api.LiveKitAPI(
                url=LIVEKIT_URL,
                api_key=LIVEKIT_API_KEY,
                api_secret=LIVEKIT_API_SECRET
            )
            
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
