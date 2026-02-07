[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Deployment Overview](./directory_map.md)
***

# Deployment Logic Diagram: Dockerfile

This flowchart visualizes the multi-stage build process defined in the `Dockerfile`.

```mermaid
graph TD
    subgraph "Stage 1: frontend-builder"
        A[Start: FROM node:18-alpine] --> B[WORKDIR /app/frontend];
        B --> C[COPY package*.json ./];
        C --> D[RUN npm install];
        D --> E[COPY frontend/ ./];
        E --> F[RUN npm run build];
        F --> G[Result: /app/frontend/dist];
    end

    subgraph "Stage 2: backend (Final Image)"
        H[Start: FROM python:3.12-slim] --> I[Install system dependencies (tesseract, poppler)];
        I --> J[WORKDIR /app];
        J --> K[COPY requirements.txt .];
        K --> L[RUN pip install -r requirements.txt];
        L --> M[COPY api/, core/, templates/, assets/];
        M --> N[COPY --from=frontend-builder /app/frontend/dist ./static];
        N --> O[EXPOSE 8000];
        O --> P[CMD uvicorn ...];
    end

    style "Stage 1: frontend-builder" fill:#f0f0f0,stroke:#333
    style "Stage 2: backend (Final Image)" fill:#d1ffd6,stroke:#333
```

### Logic Description

The `Dockerfile` uses a **multi-stage build** strategy to create a single, self-contained, and optimized production image.

1.  **Stage 1 (`frontend-builder`)**:
    -   This stage is based on a Node.js image.
    -   It is dedicated entirely to building the static frontend assets.
    -   It copies the `package.json` files and runs `npm install` first to leverage Docker's layer caching.
    -   It then copies the rest of the `frontend` source code and runs `npm run build`.
    -   The result of this stage is a `dist` folder containing the compiled and minified HTML, CSS, and JavaScript files for the React SPA. This stage is then discarded, and only its `dist` folder is kept.

2.  **Stage 2 (`backend`)**:
    -   This is the final stage, based on a slim Python image.
    -   It installs necessary system dependencies for document processing (like Tesseract for OCR).
    -   It installs all Python dependencies from `requirements.txt`.
    -   It copies the backend source code (`api/`, `core/`, etc.).
    -   **Crucially**, it uses a `COPY --from=frontend-builder` command to copy the `dist` folder from the first stage into a directory named `static/`. This combines the built frontend with the backend code.
    -   Finally, it exposes port `8000` and sets the `CMD` to run the Uvicorn server. The FastAPI application in `api/main.py` is configured to serve static files from this `static/` directory, creating a single, cohesive application server.

This approach is highly efficient because the final image does not contain any of the Node.js development dependencies, build tools, or intermediate files, resulting in a smaller and more secure production container.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Deployment Overview](./directory_map.md)
