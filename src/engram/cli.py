import warnings
warnings.warn("engram.cli is deprecated; import episodai.cli instead.", DeprecationWarning, stacklevel=2)
from episodai.cli import *  # noqa: F401,F403

if __name__ == "__main__":
    main()
