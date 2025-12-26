from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from connection_manager import ConnectionManager
import asyncio
import aio_pika
import os
import json
import logging
import uuid
from typing import Optional

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("distributed-socket-app")

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/")
EXCHANGE_NAME = "chat_events"
INSTANCE_ID = f"backend-{uuid.uuid4().hex[:8]}"
QUEUE_NAME = f"queue-{INSTANCE_ID}"

# Global RabbitMQ objects
connection: Optional[aio_pika.Connection] = None
channel: Optional[aio_pika.Channel] = None
exchange: Optional[aio_pika.Exchange] = None
queue: Optional[aio_pika.Queue] = None

async def on_room_join(room_id: str):
    """Callback when the first user joins a room on this server."""
    if queue and exchange:
        routing_key = f"room.{room_id}"
        await queue.bind(exchange, routing_key=routing_key)
        logger.info(f"Bound queue {QUEUE_NAME} to {EXCHANGE_NAME} with key {routing_key}")

async def on_room_leave(room_id: str):
    """Callback when the last user leaves a room on this server."""
    if queue and exchange:
        routing_key = f"room.{room_id}"
        await queue.unbind(exchange, routing_key=routing_key)
        logger.info(f"Unbound queue {QUEUE_NAME} from {EXCHANGE_NAME} with key {routing_key}")

# Initialize manager with callbacks
manager = ConnectionManager(on_room_join=on_room_join, on_room_leave=on_room_leave)

async def process_message(message: aio_pika.IncomingMessage):
    async with message.process():
        try:
            data = json.loads(message.body.decode())
            room_id = data.get("room_id")
            logger.info(f"Received message for room: {room_id}")
            if room_id:
                await manager.broadcast(data, room_id)
        except Exception as e:
            logger.error(f"Error processing message: {e}")

@app.on_event("startup")
async def startup_event():
    global connection, channel, exchange, queue
    logger.info(f"Connecting to RabbitMQ at {RABBITMQ_URL} as {INSTANCE_ID}")
    
    try:
        connection = await aio_pika.connect_robust(RABBITMQ_URL)
        channel = await connection.channel()
        
        # Declare Topic Exchange
        exchange = await channel.declare_exchange(
            EXCHANGE_NAME, 
            aio_pika.ExchangeType.TOPIC, 
            durable=True
        )
        
        # Declare Exclusive Queue for this instance (auto-delete when connection closes)
        queue = await channel.declare_queue(
            QUEUE_NAME, 
            exclusive=True, 
            auto_delete=True
        )
        
        # Start consuming
        await queue.consume(process_message)
        logger.info("RabbitMQ Consumer started")
        
    except Exception as e:
        logger.error(f"Failed to connect to RabbitMQ: {e}")
        # In a real app, we might want to crash or retry hard here

@app.on_event("shutdown")
async def shutdown_event():
    if connection:
        await connection.close()

@app.get("/rooms/{room_id}/stats")
async def get_room_stats(room_id: str):
    count = manager.get_room_count(room_id)
    return {"room_id": room_id, "user_count": count}

@app.websocket("/ws/{room_id}/{client_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: str, client_id: int):
    await manager.connect(websocket, room_id)
    await manager.register_presence(room_id, client_id)
    try:
        while True:
            data = await websocket.receive_text()
            logger.info(f"Received from {client_id} in {room_id}: {data}")
            
            message = {
                "client_id": client_id,
                "room_id": room_id,
                "message": data,
                "server_id": os.uname().nodename # To visualize which server processed it
            }
            
            # Publish to RabbitMQ Topic Exchange
            if exchange:
                try:
                    await exchange.publish(
                        aio_pika.Message(body=json.dumps(message).encode()),
                        routing_key=f"room.{room_id}"
                    )
                    logger.info(f"Published to RabbitMQ: key=room.{room_id}")
                except Exception as e:
                    logger.error(f"Failed to publish message: {e}")
            else:
                logger.error("Exchange not initialized")
            
    except WebSocketDisconnect:
        await manager.disconnect(websocket, room_id)
        await manager.unregister_presence(room_id, client_id)
