"""Task storage module for Edgar API."""
from app.api.edgar.schemas import TaskInfo

# Global task storage
tasks: dict[str, TaskInfo] = {}
