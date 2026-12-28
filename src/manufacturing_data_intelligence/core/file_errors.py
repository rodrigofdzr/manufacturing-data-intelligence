"""Why a whole file was refused. The messages are written to be shown to users."""


class UnusableFileError(Exception):
    """The file can't be analyzed at all, so there are no rows to report on."""


class UnsupportedFileTypeError(Exception):
    """The file is of a type we don't read. Separate, because nothing is wrong with the file."""
