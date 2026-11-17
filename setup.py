from setuptools import setup, find_packages

setup(
    name="clean-axi",
    version="0.3.0",
    packages=find_packages(),
    entry_points={
        "console_scripts": [
            "clean-axi=clean_axi.cli:main",
        ],
    },
)
