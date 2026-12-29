#!/usr/bin/env python

from setuptools import setup, find_packages

setup(
  name='movie_database',
  description='Local Media database sourced from IMDB',
  author='Jason Willems',
  author_email='hello@jasonwillems.com',
  url='https://github.com/at1as/Media-Database',
  packages=find_packages(include=["src", "src.*"]),
  python_requires=">=3.10",
  install_requires=[
    "imdbinfo @ git+https://github.com/at1as/imdbinfo.git@8f9cc97ebd5c7557bed9f73ad8571c0ee043bfb1",
    "jinja2", "lxml", "pymediainfo", "requests", "urllib3",
  ],
)
