import warnings
warnings.warn("engram.ingest is deprecated; import episodai.ingest instead.", DeprecationWarning, stacklevel=2)
from episodai.ingest import *  # noqa: F401,F403
