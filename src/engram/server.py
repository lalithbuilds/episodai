import warnings
warnings.warn("engram.server is deprecated; import episodai.server instead.", DeprecationWarning, stacklevel=2)
from episodai.server import *  # noqa: F401,F403

if __name__ == "__main__":
    main()
