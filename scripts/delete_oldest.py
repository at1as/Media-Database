"""Stage a movie catalog with the oldest N retrievals removed."""
import argparse
from _staging import load, stage


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("n", type=int)
  limit = parser.parse_args().n
  if limit < 1:
    parser.error("n must be positive")
  movies = load("_data/movie_data.json")
  for title in sorted(movies, key=lambda key: movies[key]["info_retrieved"])[:limit]:
    print(f"Omitting {title}")
    del movies[title]
  stage("temp-deleted", movies)


if __name__ == "__main__":
  main()
