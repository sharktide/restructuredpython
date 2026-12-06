# Copyright 2025 Rihaan Meher

# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

#     http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Portable, UTF-8 file I/O compatible with the former native libio API."""
from pathlib import Path


def check_file_exists(filename):
    return int(Path(filename).is_file())


def read_file(filename):
    try:
        return Path(filename).read_text(encoding="utf-8-sig")
    except OSError:
        return None


def write_file(filename, data):
    try:
        Path(filename).write_text(data, encoding="utf-8", newline="\n")
    except OSError:
        return 0
    return 1


def read_binary_file(filename):
    try:
        return Path(filename).read_bytes()
    except OSError:
        return None
