import warnings
warnings.warn("The 'engram' package is deprecated; import 'episodai' instead.", DeprecationWarning, stacklevel=2)
import episodai
from episodai import *  # noqa: F401,F403
__version__ = episodai.__version__
