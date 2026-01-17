# Voicecare-web

Voicecare-web is a healthcare triage application that uses voice input to assess patient risk levels. It consists of a Flask backend for processing and a static HTML/JS frontend.

## Prerequisites

- [Python 3.8+](https://www.python.org/downloads/)
- [pip](https://pip.pypa.io/en/stable/installation/)

## Setup & Running

### Backend

The backend handles the risk assessment logic.

1.  Navigate to the `backend` directory:
    ```bash
    cd backend
    ```

2.  Create a virtual environment:
    ```bash
    # Windows
    python -m venv venv
    ```

3.  Activate the virtual environment:
    ```bash
    # Windows
    .\venv\Scripts\activate
    ```

4.  Install dependencies:
    ```bash
    pip install -r requirements.txt
    ```

5.  Run the Flask application:
    ```bash
    python app.py
    ```

The backend server typically starts on `http://127.0.0.1:5000`.

### Frontend

The frontend is a static website.

1.  Navigate to the `frontend` directory.
2.  Open `homepage.html` (or `voicecare.html`) directly in your web browser.

## Project Structure

- `backend/`: Contains the Flask application, risk models, and API routes.
- `frontend/`: Contains the HTML, CSS, and JavaScript files for the user interface.
