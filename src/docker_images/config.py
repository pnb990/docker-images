# SPDX-FileCopyrightText: 2025 Pierre-Noel Bouteville  <pnb990@gmail.com>
#
# SPDX-License-Identifier: BSD-3-Clause

"""
Configuration library
"""

from io import TextIOWrapper
from pathlib import Path
from typing import Any, Iterator, cast

import yaml


def yaml_include_constructor(
    loader: yaml.Loader | yaml.FullLoader | yaml.UnsafeLoader, node: yaml.Node
) -> object:
    """
    YAML include hook implementation

    Args:
        loader: YAML loader reading the including file
        node: scalar node holding the path, relative to the including file

    Returns:
        The parsed content of the included file
    """

    assert isinstance(node, yaml.ScalarNode)
    stream = cast(TextIOWrapper, loader.stream)
    filename = Path(stream.name).parent / loader.construct_scalar(node)

    with open(filename, "r", encoding="utf-8") as file:
        return yaml.load(file, type(loader))


def yaml_file_to_str_constructor(
    loader: yaml.Loader | yaml.FullLoader | yaml.UnsafeLoader, node: yaml.Node
) -> str:
    """
    YAML include string file hook implementation

    Args:
        loader: YAML loader reading the including file
        node: scalar node holding the path of the file to inline

    Returns:
        The file content wrapped in double quotes
    """

    assert isinstance(node, yaml.ScalarNode)
    filename = loader.construct_scalar(node)

    with open(filename, "r", encoding="utf-8") as loaded_file:
        data = loaded_file.read()
        return f'"{data}"'


yaml.add_constructor("!include", yaml_include_constructor)
yaml.add_constructor("!file_to_str", yaml_file_to_str_constructor)


class ConfigError(Exception):
    """Configuration error"""


class ConfigNode:
    """Configuration class"""

    def __init__(
        self,
        name: str,
        parent: "ConfigNode | None" = None,
        data: dict[str, Any] | None = None,
        default: dict[str, Any] | None = None,
    ) -> None:
        """
        Build a node

        Args:
            name: node name, one segment of its path
            parent: enclosing node, None for the root
            data: values of the node
            default: values used for the names missing from data
        """
        self._default = default or {}
        self._name = name
        self._parent = parent
        self._data = data or {}

    def set_default(self, default: dict[str, Any]) -> None:
        """
        Set default value data

        Args:
            default: values merged into the node for the missing names
        """
        self._default = default
        for name, val in self._default.items():
            if name not in self._data:
                self._data[name] = val

    def get_name(self) -> str:
        """
        Get configuration node name

        Returns:
            The node name
        """
        return self._name

    def get_parent(self) -> "ConfigNode | None":
        """
        Get configuration node parent

        Returns:
            The enclosing node, None for the root
        """
        return self._parent

    def __str__(self) -> str:
        """Convert configuration node to string"""
        return f"ConfigNode path:{self.path}"

    def __iter__(self) -> Iterator[Any]:
        """
        Iterate over configuration node key/values

        Returns:
            An iterator over the keys of a dict or the items of a list

        Raises:
            ConfigError: if the node holds neither a dict nor a list
        """
        node_data = self._data
        if not node_data:
            node_data = self._default

        if not isinstance(node_data, (dict, list)):
            raise ConfigError(f"Cannot iterate over {self}")

        return iter(node_data)

    def items(self) -> Iterator[tuple[str, Any]]:
        """
        Iterate over configuration node key/values

        Returns:
            An iterator of (name, value) pairs, dict values wrapped as nodes

        Raises:
            ConfigError: if the node does not hold a dict
        """
        value = self._data
        if not value:
            value = self._default

        if isinstance(value, dict):

            def dict_iterator(
                content: dict[str, Any],
            ) -> Iterator[tuple[str, Any]]:
                """
                Wrap the dict values as nodes

                Args:
                    content: dict to walk

                Yields:
                    (name, value) pairs
                """
                for name, value in content.items():
                    if isinstance(value, dict):
                        value = ConfigNode(name, self, data=value)
                    yield name, value

            return dict_iterator(value)

        raise ConfigError(f"Cannot iterate over {self}")

    @property
    def path(self) -> str:
        """
        Get path to configuration node

        Returns:
            The names from the root to this node, joined by "/"
        """
        path = []
        cfgnode = self
        while cfgnode is not None:
            path.insert(0, cfgnode.get_name())
            cfgnode = cfgnode.get_parent()
        return "/".join(path)

    def to_dict(self) -> dict[str, Any]:
        """
        Convert configuration node key/value to dict

        Returns:
            The defaults overridden by the data
        """
        _dict = {}
        for name, val in self._default.items():
            _dict[name] = val
        for name, val in self._data.items():
            _dict[name] = val
        return _dict

    def get(self, name: str, default: object = None) -> object:
        """
        Get configuration value of name

        Args:
            name: key to look up
            default: value returned when the key is invalid

        Returns:
            The configuration value, or default
        """
        try:
            result = getattr(self, name)
        except ConfigError:
            result = default
        return result

    # The shape comes from the YAML file, so nothing more precise than Any
    # can be promised to a type checker here.
    def __getattr__(self, name: str) -> Any:  # noqa: ANN401
        """
        Give configuration of name

        Args:
            name: key to look up

        Returns:
            The value, dicts and lists of dicts wrapped as nodes

        Raises:
            ConfigError: if the name is in neither the data nor the defaults
        """
        try:
            if name in self._data:
                val = self._data[name]
            else:
                val = self._default[name]

            if isinstance(val, dict):
                val = ConfigNode(
                    name, self, data=val, default=self._default.get(name)
                )
            elif isinstance(val, list):
                for idx, item in enumerate(val):
                    if isinstance(item, dict):
                        val[idx] = ConfigNode(
                            name,
                            self,
                            data=item,
                            default=self._default.get(name),
                        )
        except KeyError as error:
            raise ConfigError(
                f"Invalid attribute '{name}' for {self}"
            ) from error
        return val

    def __getitem__(self, key: str) -> Any:  # noqa: ANN401
        """
        Get configuration item of key

        Args:
            key: key to look up

        Returns:
            The value, see __getattr__

        Raises:
            ConfigError: if the key is unknown
        """
        return self.__getattr__(key)


class Config(ConfigNode):
    """Configuration class"""

    def __init__(self, file: str | Path) -> None:
        """
        Build the root node and load the file

        Args:
            file: configuration file path, "~" is expanded

        Raises:
            ConfigError: if the file is missing or is not valid YAML
        """
        self._data = {}
        self._default = {}
        self._file = Path(file).expanduser()
        super().__init__(name="")
        self.load()

    def load(self, file: Path | None = None) -> None:
        """
        Load configuration

        Args:
            file: file to load instead of the current one

        Raises:
            ConfigError: if the file is missing or is not valid YAML
        """
        try:
            if file is not None:
                self._file = file

            with open(self._file, encoding="utf-8") as fd:
                self._data = yaml.full_load(fd)

        except (yaml.YAMLError, FileNotFoundError) as error:
            raise ConfigError(
                f"Failed to load '{self._file}': {error}"
            ) from error

    def save(self) -> None:
        """Save configuration to the file it was loaded from"""
        with open(self._file, "w", encoding="utf-8") as file:
            yaml.dump(self._data, file, indent=4)
