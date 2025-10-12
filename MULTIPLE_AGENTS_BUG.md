# Multiple Agents Bug - Root Cause Analysis

## The Problem

Multiple drone agents are being spawned in the same room, each consuming API quota independently. This causes:
- 🔴 **Quota exhaustion** (2-3x faster than expected)
- 🔴 **Duplicate analysis** (wasted API calls)
- 🔴 **Multiple chat messages** (confusing UI)

## Root Cause

### Current Behavior (BROKEN)
```python
def generate_token(self):
    """Generates a LiveKit access token for a viewer and dispatches agent."""
    
    # ... token generation code ...
    
    # ❌ PROBLEM: Dispatches agent EVERY time a viewer gets a token
    threading.Thread(target=self._dispatch_agent_sync, daemon=True).start()
```

### When This Happens

**Every time:**
1. User opens/refreshes the webpage → `GET /token` → **Agent dispatched**
2. User opens in a new tab → `GET /token` → **Agent dispatched**
3. Network reconnection → `GET /token` → **Agent dispatched**
4. Multiple users open the page → Each `GET /token` → **Agent dispatched**

### Example Timeline
```
10:00:00 - User opens page → Agent #1 dispatched
10:00:05 - User refreshes page → Agent #2 dispatched (duplicate!)
10:00:10 - User opens in new tab → Agent #3 dispatched (duplicate!)
10:01:00 - Agent #1 making API calls
10:01:00 - Agent #2 making API calls (same frame!)
10:01:00 - Agent #3 making API calls (same frame!)
Result: 3x quota consumption! 🔥
```

## Why Multiple Agents Are Bad

### 1. Quota Consumption
- **Expected:** 12 requests/min = 720/hour
- **With 3 agents:** 36 requests/min = 2,160/hour
- **Impact:** 3x faster quota exhaustion

### 2. Duplicate Work
- All agents analyze the **same frames**
- All agents send **identical analysis** to frontend
- **Waste:** 66% of API calls are duplicates

### 3. User Experience
- Multiple chat messages with same content
- Confusing "which agent is active?"
- Higher latency due to quota limits

## The Solution

### Option 1: Check if Agent Already Exists (RECOMMENDED)
```python
async def _dispatch_agent(self):
    """Dispatch agent only if not already in room"""
    try:
        lk_api = api.LiveKitAPI(...)
        
        # ✅ Check room participants first
        room_info = await lk_api.room.list_participants(
            api.ListParticipantsRequest(room=ROOM_NAME)
        )
        
        # Check if agent already exists
        for participant in room_info.participants:
            if participant.identity == "drone-agent" or "agent" in participant.name.lower():
                print(f"   ℹ️  Agent already active in room, skipping dispatch")
                await lk_api.aclose()
                return
        
        # Only dispatch if no agent found
        request = api.CreateAgentDispatchRequest(...)
        await lk_api.agent_dispatch.create_dispatch(request)
        print(f"   🤖 Agent dispatched to room: {ROOM_NAME}")
        
        await lk_api.aclose()
    except Exception as e:
        print(f"   ⚠️  Failed to dispatch agent: {e}")
```

### Option 2: Single Global Dispatch Flag
```python
# Global state
_agent_dispatched = False
_agent_dispatch_lock = threading.Lock()

def generate_token(self):
    global _agent_dispatched
    
    # ... token generation code ...
    
    # ✅ Only dispatch once per server lifetime
    with _agent_dispatch_lock:
        if not _agent_dispatched:
            threading.Thread(target=self._dispatch_agent_sync, daemon=True).start()
            _agent_dispatched = True
        else:
            print(f"   ℹ️  Agent already dispatched, skipping")
```

### Option 3: Manual Agent Management (BEST for Production)
```python
# Remove auto-dispatch entirely
def generate_token(self):
    # Just generate token, NO agent dispatch
    # ... token generation code ...
    # No threading.Thread(...) call
    
# Start agent separately:
# Terminal 1: python3 viewer_server.py
# Terminal 2: python3 drone_agent.py start
```

## Recommended Fix: Option 1 (Check Room First)

This is the **best balance** of automation and safety:

✅ **Automatic** - Still dispatches agents when needed
✅ **Safe** - Checks room state before dispatching
✅ **Robust** - Handles crashes (new agent if old one dies)
✅ **User-friendly** - No manual agent management needed

### Implementation
```python
async def _dispatch_agent(self):
    """Dispatch agent only if not already in room"""
    try:
        lk_api = api.LiveKitAPI(
            url=LIVEKIT_URL,
            api_key=LIVEKIT_API_KEY,
            api_secret=LIVEKIT_API_SECRET
        )
        
        # Check if agent already exists in room
        try:
            room_info = await lk_api.room.list_participants(
                api.ListParticipantsRequest(room=ROOM_NAME)
            )
            
            # Look for existing agent
            for participant in room_info.participants:
                if "drone-agent" in participant.identity or "agent" in participant.name.lower():
                    print(f"   ℹ️  Agent '{participant.identity}' already active, skipping dispatch")
                    await lk_api.aclose()
                    return
                    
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
```

## Testing the Fix

### Before Fix (Bug Present)
```bash
# Open multiple browser tabs
curl http://localhost:8080/token  # Agent #1
curl http://localhost:8080/token  # Agent #2 (duplicate!)
curl http://localhost:8080/token  # Agent #3 (duplicate!)
# Check logs: 3 agents dispatched
```

### After Fix (Bug Fixed)
```bash
# Open multiple browser tabs
curl http://localhost:8080/token  # Agent #1 dispatched
curl http://localhost:8080/token  # "Agent already active, skipping"
curl http://localhost:8080/token  # "Agent already active, skipping"
# Check logs: Only 1 agent active
```

## Summary

| Issue | Current | After Fix |
|-------|---------|-----------|
| **Agents per room** | 1-5+ (varies) | **1** |
| **API calls/min** | 12-60+ | **12** |
| **Quota usage** | 3-5x expected | **As expected** |
| **Duplicate work** | 66-80% | **0%** |
| **Chat messages** | Duplicates | **Single** |

**Fix:** Add room participant check before dispatching agent to prevent duplicates.
