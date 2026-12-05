import os
import shutil
import sys


def print_text(text):
    if text:
        sys.stdout.write(text + "\n")


def stdout_is_colored():
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def terminal_width():
    return shutil.get_terminal_size().columns


def print_lines(lines):
    for line in lines:
        sys.stdout.write(line + "\n")
