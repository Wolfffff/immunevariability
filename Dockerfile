# Image for the Hugging Face Space (Docker SDK). deploy_hf.py uploads this
# directory, data included, and the Space builds the image from this file.
FROM python:3.11-slim

# Spaces run the container as user 1000, so the app files must belong to it.
RUN useradd -m -u 1000 user
USER user
ENV PATH="/home/user/.local/bin:$PATH"
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --upgrade -r requirements.txt

COPY --chown=user . .

# 7860 is the port a Space forwards to; README.md declares it as app_port.
EXPOSE 7860
CMD ["shiny", "run", "app.py", "--host", "0.0.0.0", "--port", "7860"]
