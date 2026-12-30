"""Weekly meal planning from guideline templates and natural-language requests."""
from .api import PlanResult, Profile, WeekPlanner

__version__ = "0.1.0"
__all__ = ["Profile", "WeekPlanner", "PlanResult", "__version__"]
