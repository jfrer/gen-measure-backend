# backend

API for the GenMeasure Dashboard.

## Installation

Requirements: python3 and pip

1. Clone this repository `git clone git@gitlab.gwdg.de:genmeasure/backend.git`
2. Set up a [virtual environment](https://docs.python.org/3/library/venv.html#creating-virtual-environments) `python -m venv .venv`
3. Find the [venv activation script for your platform](https://docs.python.org/3/library/venv.html#how-venvs-work) and run it
4. Check that the correct venv is activated using `pip -V`. The result should be a pip version from your virtual environment folder. (And make sure the linter of your IDE uses the python version of your venv)
5. Install the requirements `pip install -r requirements.txt`

## Usage

### API

1. Change to the app directory with `cd app`
2. Start the development server with `fastapi dev main.py`
3. Open http://localhost:8000 in your browser

You can view the API documentation under http://localhost:8000/docs or http://localhost:8000/redoc

## Development

If you need to install additional dependencies, add them via `pip freeze > requirements.txt`

## Roadmap

* Add additional data sources
* Add additional data types
* Process data, provide KPIs
* Add API using FastAPI
