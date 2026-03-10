import redis
import os
from config.config import Config
from config.logger import get_logger
from typing import Dict, List

logger = get_logger()

# Fallback in-memory cache when Redis is unavailable
in_memory_cache: Dict[str, List[str]] = {}

r = None
redis_available = False
redis_type = "none"

# ============================================
# STEP 1: Try Upstash REST API (Primary)
# ============================================
rest_url = os.getenv("UPSTASH_REDIS_REST_URL")
rest_token = os.getenv("UPSTASH_REDIS_REST_TOKEN")

if rest_url and rest_token:
    try:
        from upstash_redis import Redis as UpstashRedis
        r = UpstashRedis(url=rest_url, token=rest_token)
        r.ping()
        redis_available = True
        redis_type = "REST"
        logger.info("✅ Upstash Redis (REST API) connected")
    except ImportError:
        logger.debug("⚠️ upstash_redis library not installed, trying TCP fallback...")
    except Exception as e:
        logger.debug(f"⚠️ Upstash REST failed ({type(e).__name__}): {str(e)[:80]}...")
else:
    logger.debug("⚠️ UPSTASH_REDIS_REST_URL or UPSTASH_REDIS_REST_TOKEN not set")

# ============================================
# STEP 2: Try Redis TCP as fallback
# ============================================
if not redis_available:
    try:
        redis_url = Config.REDIS_URL
        
        if not redis_url:
            logger.debug("⚠️ REDIS_URL not configured")
        else:
            if redis_url.startswith("rediss://"):
                r = redis.from_url(
                    redis_url,
                    ssl_certfile=None,
                    ssl_keyfile=None,
                    ssl_cert_reqs="none",
                    ssl_check_hostname=False,
                    decode_responses=True,
                    socket_connect_timeout=5,
                    socket_timeout=5,
                    retry_on_timeout=True
                )
            else:
                r = redis.from_url(
                    redis_url, 
                    decode_responses=True,
                    socket_connect_timeout=5,
                    socket_timeout=5
                )
            
            r.ping()
            redis_available = True
            redis_type = "TCP"
            logger.info("✅ Redis (TCP) connected")

    except Exception as e:
        logger.debug(f"⚠️ Redis TCP failed: {str(e)[:80]}...")

# ============================================
# STEP 3: Use in-memory cache as fallback
# ============================================
if not redis_available:
    redis_type = "memory"
    logger.info("📦 Using in-memory cache (Redis unavailable)")



def cache_history(user_id: str, text: str) -> bool:
    """
    Cache a message (user or assistant) in Redis or in-memory fallback.
    
    Args:
        user_id: User identifier
        text: Message text to cache
    
    Returns:
        True if successful, False otherwise
    """
    try:
        if redis_type != "none":
            if redis_type in ["REST", "TCP"] and r:
                # Use Redis
                key = f"chat:{user_id}"
                r.lpush(key, text)
                r.ltrim(key, 0, 19)  # Keep last 20 messages
                r.expire(key, 86400)  # 24 hour expiration
                return True
            elif redis_type == "memory":
                # Use in-memory fallback
                if user_id not in in_memory_cache:
                    in_memory_cache[user_id] = []
                in_memory_cache[user_id].insert(0, text)
                in_memory_cache[user_id] = in_memory_cache[user_id][:20]
                return True
        return False

    except Exception as e:
        logger.error(f"❌ Cache save failed: {e}")
        return False


def get_cache(user_id: str, limit: int = 10) -> str:
    """
    Retrieve cached conversation history for a user (Redis or in-memory).
    
    Args:
        user_id: User identifier
        limit: Number of recent messages to retrieve
    
    Returns:
        Formatted conversation history string
    """
    try:
        if redis_type in ["REST", "TCP"] and r:
            # Use Redis
            key = f"chat:{user_id}"
            items = r.lrange(key, 0, limit - 1)
            if not items:
                return ""
            history = "\n".join(reversed(items))
            return history
        elif redis_type == "memory":
            # Use in-memory fallback
            if user_id not in in_memory_cache:
                return ""
            items = in_memory_cache[user_id][:limit]
            if not items:
                return ""
            history = "\n".join(reversed(items))
            return history
        return ""

    except Exception as e:
        logger.error(f"❌ Cache fetch failed: {e}")
        return ""


def clear_cache(user_id: str) -> bool:
    """Clear conversation history for a user (Redis or in-memory)."""
    try:
        if redis_type in ["REST", "TCP"] and r:
            key = f"chat:{user_id}"
            r.delete(key)
            return True
        elif redis_type == "memory":
            if user_id in in_memory_cache:
                del in_memory_cache[user_id]
            return True
        return False
    except Exception as e:
        logger.error(f"❌ Failed to clear cache: {e}")
        return False
