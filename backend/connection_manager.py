from fastapi import WebSocket
from typing import List, Dict, Callable, Awaitable, Optional
import logging
import redis
import os

logger = logging.getLogger("distributed-socket-app")

REDIS_HOST = os.getenv("REDIS_HOST", "redis")

class ConnectionManager:
    def __init__(
        self, 
        on_room_join: Optional[Callable[[str], Awaitable[None]]] = None,
        on_room_leave: Optional[Callable[[str], Awaitable[None]]] = None
    ):
        # room_id -> list of websockets
        self.active_connections: Dict[str, List[WebSocket]] = {}
        self.redis = redis.Redis(host=REDIS_HOST, port=6379, db=0)
        self.on_room_join = on_room_join
        self.on_room_leave = on_room_leave

    async def connect(self, websocket: WebSocket, room_id: str):
        await websocket.accept()
        
        is_first_connection = room_id not in self.active_connections
        if is_first_connection:
            self.active_connections[room_id] = []
            
        self.active_connections[room_id].append(websocket)
        logger.info(f"New connection in room {room_id}. Total in room: {len(self.active_connections[room_id])}")

        # Trigger binding if this is the first local connection to this room
        if is_first_connection and self.on_room_join:
            try:
                await self.on_room_join(room_id)
                logger.info(f"Triggered on_room_join for {room_id}")
            except Exception as e:
                logger.error(f"Error in on_room_join callback: {e}")

    async def register_presence(self, room_id: str, client_id: int):
        self.redis.sadd(f"room:{room_id}:users", client_id)

    async def unregister_presence(self, room_id: str, client_id: int):
        self.redis.srem(f"room:{room_id}:users", client_id)
        
    async def disconnect(self, websocket: WebSocket, room_id: str):
        if room_id in self.active_connections:
            if websocket in self.active_connections[room_id]:
                self.active_connections[room_id].remove(websocket)
                if not self.active_connections[room_id]:
                    # Last connection left the room
                    del self.active_connections[room_id]
                    if self.on_room_leave:
                        try:
                            await self.on_room_leave(room_id)
                            logger.info(f"Triggered on_room_leave for {room_id}")
                        except Exception as e:
                            logger.error(f"Error in on_room_leave callback: {e}")
                            
            logger.info(f"Connection removed from {room_id}.")

    def get_room_count(self, room_id: str) -> int:
        return self.redis.scard(f"room:{room_id}:users")

    async def broadcast(self, message: dict, room_id: str):
        if room_id in self.active_connections:
            for connection in self.active_connections[room_id]:
                try:
                    await connection.send_json(message)
                except Exception as e:
                    logger.error(f"Error broadcasting to client in {room_id}: {e}")
