from supabase import create_client
from config.config import Config
from config.logger import get_logger
from typing import Optional

logger = get_logger()

supabase = None
supabase_available = False

# In-memory fallback for messages
in_memory_history: dict = {}

try:
    if not Config.SUPABASE_URL or not Config.SUPABASE_KEY:
        logger.warning("⚠️ SUPABASE_URL or SUPABASE_KEY not configured")
        supabase = None
    else:
        supabase = create_client(
            Config.SUPABASE_URL,
            Config.SUPABASE_KEY
        )
        # Test connection
        supabase.table("chats").select("*", count="exact").limit(1).execute()
        supabase_available = True
        logger.info("✅ Supabase database connected successfully")
except Exception as e:
    logger.warning(f"⚠️ Supabase connection failed: {e}. Using in-memory storage.")
    supabase = None


def save_message(user_id: str, role: str, text: str) -> bool:
    """
    Save a message to Supabase or in-memory storage.
    
    Args:
        user_id: User identifier
        role: Message role (user, assistant, system)
        text: Message content
    
    Returns:
        True if saved successfully, False otherwise
    """
    try:
        logger.debug(f"Saving message → {role} | {user_id}")

        if supabase and supabase_available:
            # Save to Supabase
            supabase.table("chats").insert({
                "user_id": user_id,
                "role": role,
                "message": text
            }).execute()
            logger.debug(f"✅ Message saved to Supabase for {user_id}")
            return True
        else:
            # Fallback to in-memory storage
            if user_id not in in_memory_history:
                in_memory_history[user_id] = []
            
            in_memory_history[user_id].append({
                "user_id": user_id,
                "role": role,
                "message": text
            })
            
            # Keep only last 50 messages per user
            if len(in_memory_history[user_id]) > 50:
                in_memory_history[user_id] = in_memory_history[user_id][-50:]
            
            logger.debug(f"✅ Message saved to memory for {user_id}")
            return True

    except Exception as e:
        logger.error(f"❌ Failed to save message: {e}")
        return False


def get_history(user_id: str, limit: int = 10) -> str:
    """
    Retrieve message history for a user from Supabase or in-memory storage.
    
    Args:
        user_id: User identifier
        limit: Maximum number of messages to retrieve
    
    Returns:
        Formatted message history string
    """
    try:
        logger.debug(f"Fetching history for {user_id}")
        
        if supabase and supabase_available:
            # Fetch from Supabase
            data = (
                supabase.table("chats")
                .select("*")
                .eq("user_id", user_id)
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
            )
            msgs = data.data[::-1]  # Reverse to chronological order
            history = "\n".join(
                [f"{m['role']}: {m['message']}" for m in msgs]
            )
            logger.debug(f"✅ Retrieved {len(msgs)} messages from Supabase for {user_id}")
            return history
        else:
            # Fallback to in-memory storage
            if user_id not in in_memory_history:
                logger.debug(f"No history found for {user_id} (in-memory)")
                return ""
            
            msgs = in_memory_history[user_id][-limit:]  # Get last N messages
            history = "\n".join(
                [f"{m['role']}: {m['message']}" for m in msgs]
            )
            logger.debug(f"✅ Retrieved {len(msgs)} messages from memory for {user_id}")
            return history

    except Exception as e:
        logger.error(f"❌ Failed to fetch history: {e}")
        return ""
