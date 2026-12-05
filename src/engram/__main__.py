import warnings
warnings.warn("engram.__main__ is deprecated; import episodai.__main__ instead.", DeprecationWarning, stacklevel=2)
from episodai.__main__ import *  # noqa: F401,F403

if __name__ == "__main__":
    main()
