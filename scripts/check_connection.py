import os
import sys
import urllib.request
import urllib.error

# PostgreSQL check (requires psycopg2 or similar, but we can do a simple socket check)
import socket

def check_postgres(host, port):
    print(f"Checking PostgreSQL at {host}:{port}...")
    try:
        s = socket.create_connection((host, port), timeout=5)
        s.close()
        print("✅ PostgreSQL connection successful.")
        return True
    except Exception as e:
        print(f"❌ PostgreSQL connection failed: {e}")
        return False

def check_ollama(url):
    print(f"Checking Ollama at {url}...")
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=5) as response:
            if response.status == 200:
                print("✅ Ollama connection successful.")
                return True
    except Exception as e:
        print(f"❌ Ollama connection failed: {e}")
    return False

if __name__ == "__main__":
    db_host = os.environ.get("POSTGRES_HOST", "localhost")
    db_port = int(os.environ.get("POSTGRES_PORT", 5432))
    ollama_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")

    db_ok = check_postgres(db_host, db_port)
    ollama_ok = check_ollama(ollama_url)

    if db_ok and ollama_ok:
        print("\nAll infrastructure checks passed! 🚀")
        sys.exit(0)
    else:
        print("\nSome infrastructure checks failed. ⚠️")
        sys.exit(1)
