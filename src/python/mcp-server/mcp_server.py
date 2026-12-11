from flask import Flask, jsonify, request
import os
import glob

app = Flask(__name__)
# Folder where code is read from / written to. Defaults to the developer PC path; inside the
# container it is set through the CODE_FOLDER environment variable (mounted volume).
CODE_FOLDER = os.environ.get("CODE_FOLDER", "C:/work/local-models/src")
HOST = os.environ.get("MCP_HOST", "0.0.0.0")
PORT = int(os.environ.get("MCP_PORT", "5000"))
DEBUG = os.environ.get("MCP_DEBUG", "false").lower() == "true"

# Garante que a pasta principal existe
if not os.path.exists(CODE_FOLDER):
    os.makedirs(CODE_FOLDER)

@app.route('/list_files', methods=['GET'])
def list_files():
    # Se não for especificada nenhuma subpasta, lista a pasta principal
    subpasta = request.args.get('subpasta', '')  # ou use <subpasta> no URL
    if not subpasta:
        files = glob.glob(os.path.join(CODE_FOLDER, "*"))
    else:
        path = os.path.join(CODE_FOLDER, subpasta)
        if not os.path.exists(path):
            return jsonify({"error": "Subpasta não encontrada"}), 404
        files = glob.glob(os.path.join(path, "*"))
    file_names = [os.path.basename(f) for f in files]
    return jsonify({"files": file_names})

@app.route('/read_file/<filename>', methods=['GET'])
def read_file(filename):
    file_path = os.path.join(CODE_FOLDER, filename)
    if not os.path.exists(file_path):
        return jsonify({"error": "Arquivo não encontrado"}), 404
    with open(file_path, "r") as f:
        content = f.read()
    return jsonify({"filename": filename, "content": content})

@app.route('/generate_code', methods=['POST'])
def generate_code():
    data = request.json
    content = data.get("content", "")
    filename = data.get("filename", "generated.py")

    file_path = os.path.join(CODE_FOLDER, filename)
    with open(file_path, "w") as f:
        f.write(content)
    return jsonify({"message": "Arquivo gerado com sucesso", "filename": filename})

@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({"status": "healthy"})

if __name__ == "__main__":
    # Bind to 0.0.0.0 so other pods (llm-server) can reach the service, not only localhost.
    app.run(host=HOST, port=PORT, debug=DEBUG)
