
# University Neo4j App

This application is a **Streamlit-based frontend** for managing a university database using **Neo4j**. It provides an interactive web interface for handling lectures, students, professors, exams, and audit notifications, all stored in a graph database.

## Features & Capabilities

- **Lecture Participants**: View, add, and edit students enrolled in lectures.
- **Search Lectures**: Search lectures by topic, ID, professor, exam room, or date.
- **Grade Students**: Assign and view grades for students' exams.
- **Delete Student**: Remove a student and automatically create an audit notification.
- **People Connection**: Find relationships between any two people (classmates, colleagues, teacher-student).
- **Find All Paths**: Explore all paths between any two nodes in the graph (students, professors, lectures, exams).
- **Notifications**: View an audit log of all deletion events.

## Setup & Installation

1. **Clone the repository** and navigate to the project folder.
2. **Install dependencies with [uv](https://docs.astral.sh/uv/)**:
	```sh
	# Install uv if you don't have it
    https://docs.astral.sh/uv/getting-started/installation/

	# Install all dependencies from pyproject.toml and uv.lock:
	uv sync
	```
3. **Configure environment variables**:
	- Create a `.env` file or set the following variables:
	  - `NEO4J_URI` (default: `bolt://localhost:7687`)
	  - `NEO4J_USER` (default: `neo4j`)
	  - `NEO4J_PASSWORD` (your Neo4j password)

## Running the Application

Start the Streamlit app with:

```sh
# Activate the .venv

streamlit run main.py
```

The app will open in your browser. Use the sidebar to:
- Set Neo4j connection details
- Navigate between features (participants, search, grading, etc.)

## Project Structure

- `main.py` - Streamlit UI and application logic
- `db.py` - Database access layer
- `data.cypher` - Cypher data
