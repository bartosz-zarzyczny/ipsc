FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    cabextract \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY app.py database.py division_import.py match_import.py ranking.py region_list.py winmss_results.py ./
COPY routes/ ./routes/
COPY templates/ ./templates/
COPY static/ ./static/

# Aplikacja działa jako zwykły użytkownik i zapisuje tylko w /app/data
RUN groupadd --system --gid 10001 ipsc \
    && useradd --system --uid 10001 --gid ipsc --no-create-home ipsc \
    && mkdir -p /app/data \
    && chown ipsc:ipsc /app/data

# Expose port
EXPOSE 5000

# Bez SECRET_KEY aplikacja w trybie produkcyjnym nie wystartuje
ENV FLASK_ENV=production \
    FLASK_APP=app.py \
    PYTHONUNBUFFERED=1

# Kontener startuje jako root tylko po to, żeby przejąć zamontowany katalog
# danych (tworzy go Docker albo wcześniejsza wersja obrazu działająca jako root),
# po czym uruchamia polecenie jako użytkownik ipsc.
ENTRYPOINT ["/bin/sh", "-c", "if [ \"$(id -u)\" = 0 ]; then chown -R ipsc:ipsc /app/data; exec setpriv --reuid=ipsc --regid=ipsc --init-groups \"$0\" \"$@\"; fi; exec \"$0\" \"$@\""]

# Jeden proces z wątkami: limit logowania (memory://) jest liczony w procesie.
# Limit czasu z zapasem na rozpakowanie pliku .cab (do 120 s).
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", \
     "--timeout", "180", "--access-logfile", "-", "--no-control-socket", "app:app"]
