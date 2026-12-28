"""Why a whole file was refused. The messages are written to be shown to users."""


class UnusableFileError(Exception):
    """The file can't be analyzed at all, so there are no rows to report on."""


class UnsupportedFileTypeError(Exception):
    """The file is of a type we don't read. Separate, because nothing is wrong with the file."""


class TooManyErrorsError(Exception):
    """The file has more Field Errors than the caller allows. Separate, because the limit is theirs.

    Every error is kept to be reported, so without a limit a small file can fill the memory.
    """

    def __init__(self, max_field_errors: int) -> None:
        super().__init__(
            f"The file has more than {max_field_errors:,} errors, so it was not analyzed. "
            "Check that its columns and values have the right format."
        )


class TooManyPairsError(Exception):
    """The file has more Machine and Product pairs than the caller allows.

    Every pair has its own counts, so a file where each row is a new pair can fill the memory too.
    """

    def __init__(self, max_pairs: int) -> None:
        super().__init__(
            f"The file has more than {max_pairs:,} different pairs of Machine and Product, "
            "so it was not analyzed. "
            "Check that the Machine ID and Product ID columns hold the right values."
        )
