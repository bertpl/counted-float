"""This module defines the base class of all models that users can print."""

from pydantic import BaseModel


class JsonReprModel(BaseModel):
    """A `JsonReprModel` is a pydantic model that prints itself as indented JSON.

    This only affects `repr()`, `str()` and `show()`. Serializing a model to a file works as in any other
    pydantic model.
    """

    def __repr__(self) -> str:
        """Return the same text as `str()`."""
        return str(self)

    def __str__(self) -> str:
        """Return the model as indented JSON, with a readable label for each flop type."""
        # `FlopWeights` and `FlopsBenchmarkResults` read this context, and then use the labels of the flop
        # types as keys. Files hold the names of the flop types.
        return self.model_dump_json(indent=4, context={"display": True})

    def show(self) -> None:
        """Print the model as indented JSON, with a readable label for each flop type."""
        print(self.model_dump_json(indent=4, context={"display": True}))
