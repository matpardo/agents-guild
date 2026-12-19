import os

os.environ["GIT_CONFIG_COUNT"] = "2"
os.environ["GIT_CONFIG_KEY_0"] = "commit.gpgsign"
os.environ["GIT_CONFIG_VALUE_0"] = "false"
os.environ["GIT_CONFIG_KEY_1"] = "tag.gpgsign"
os.environ["GIT_CONFIG_VALUE_1"] = "false"
