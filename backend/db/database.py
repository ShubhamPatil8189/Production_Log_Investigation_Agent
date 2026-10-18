from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING
from config import settings
import logging

logger = logging.getLogger(__name__)

client: AsyncIOMotorClient = None
db = None


async def connect_db():
    global client, db
    client = AsyncIOMotorClient(settings.mongodb_url)
    db = client[settings.mongodb_db_name]
    await create_indexes()
    logger.info(f"Connected to MongoDB: {settings.mongodb_db_name}")


async def close_db():
    global client
    if client:
        client.close()
        logger.info("MongoDB connection closed")


async def create_indexes():
    # logs collection
    await db.logs.create_index([("session_id", ASCENDING)])
    await db.logs.create_index([("timestamp", DESCENDING)])
    await db.logs.create_index([("level", ASCENDING)])
    await db.logs.create_index([("service", ASCENDING)])
    await db.logs.create_index([("is_anomaly", ASCENDING)])

    # anomalies collection
    await db.anomalies.create_index([("session_id", ASCENDING)])
    await db.anomalies.create_index([("timestamp", DESCENDING)])
    await db.anomalies.create_index([("score", DESCENDING)])

    # incidents collection
    await db.incidents.create_index([("session_id", ASCENDING)])
    await db.incidents.create_index([("created_at", DESCENDING)])

    # reports collection
    await db.reports.create_index([("session_id", ASCENDING)])
    await db.reports.create_index([("created_at", DESCENDING)])

    logger.info("MongoDB indexes created")


def get_db():
    return db
