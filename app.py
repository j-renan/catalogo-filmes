import json
import os
import uuid
from functools import wraps

from flask import Flask, request, jsonify, render_template, redirect, url_for, session
from psycopg2.extras import RealDictCursor
from werkzeug.utils import secure_filename
from database import get_connection
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY")

# Configuração de upload de imagens
UPLOAD_FOLDER = os.path.join(app.static_folder, 'uploads')
ALLOWED_EXTENSIONS = ['png', 'jpg', 'jpeg', 'gif', 'webp']
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

users = {
    "renan@gmail.com": generate_password_hash("1234")
}


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


def arquivos_permitidos(filename):
    if '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS:
        return True
    return False


def salvar_upload(file):
    """Salva o arquivo de upload e retorna o caminho relativo ao static."""
    if file and file.filename and arquivos_permitidos(file.filename):
        ext = file.filename.rsplit('.', 1)[1].lower()
        unique_name = f"{uuid.uuid4().hex}.{ext}"
        filepath = os.path.join(UPLOAD_FOLDER, unique_name)
        file.save(filepath)
        return f"uploads/{unique_name}"
    return None


def delete_upload(url_capa):
    """Remove o arquivo de imagem do disco, se existir."""
    if url_capa:
        filepath = os.path.join(app.static_folder, url_capa)
        if os.path.exists(filepath):
            os.remove(filepath)

# Teste API
@app.route('/api', methods=['GET'])
def home():
    return jsonify({"message": "API de catalogo de filmes"}), 200

# Ping
@app.route('/ping', methods=['GET'])
def ping():
    conn = get_connection()
    conn.close()
    return jsonify({"message": "pong! API Rodando!", "db": str(conn)}), 200


# Listar todos os filmes
@app.route('/filmes', methods=['GET'])
@login_required
def listar_filmes():
    print('upload files---------------', UPLOAD_FOLDER, flush=True)
    sql = "SELECT * FROM filmes"
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute(sql)
        filmes = cursor.fetchall()
        conn.close()
        return render_template("index.html", filmes=filmes)
    except Exception as ex:
        print('erro: ', str(ex))
        return jsonify({"message": "erro ao listar filmes"}), 500

@app.route("/novo", methods=["GET", "POST"])
@login_required
def novo_filme():
    sql = "INSERT INTO filmes (titulo, genero, ano, url_capa) VALUES (%s, %s, %s, %s)"
    try:
        if request.method == "POST":
            titulo = request.form["titulo"]
            genero = request.form["genero"]
            ano = request.form["ano"]

            # Upload da imagem de capa
            url_capa = None
            if 'capa' in request.files:
                url_capa = salvar_upload(request.files['capa'])

            params = [titulo, genero, ano, url_capa]

            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(sql, params)
            conn.commit()
            conn.close()
            return redirect(url_for("listar_filmes"))

        return render_template("novo_filme.html")
    except Exception as ex:
        print('erro: ', str(ex))
        return jsonify({"message": "erro ao cadastrar filme"}), 500


@app.route("/editar/<int:id>", methods=["GET", "POST"])
@login_required
def editar_filme(id):
    try:
        conn = get_connection()
        if request.method == "POST":
            titulo = request.form["titulo"]
            genero = request.form["genero"]
            ano = request.form["ano"]

            # Verifica se uma nova imagem foi enviada
            nova_capa = None
            if 'capa' in request.files and request.files['capa'].filename:
                nova_capa = salvar_upload(request.files['capa'])

            if nova_capa:
                # Busca a imagem antiga para deletar do disco
                cursor = conn.cursor(cursor_factory=RealDictCursor)
                cursor.execute("SELECT url_capa FROM filmes WHERE id = %s", [id])
                filme_antigo = cursor.fetchone()
                if filme_antigo and filme_antigo['url_capa']:
                    delete_upload(filme_antigo['url_capa'])

                sql_update = "UPDATE filmes SET titulo = %s, genero = %s, ano = %s, url_capa = %s WHERE id = %s"
                params = [titulo, genero, ano, nova_capa, id]
            else:
                # Mantém a imagem atual
                sql_update = "UPDATE filmes SET titulo = %s, genero = %s, ano = %s WHERE id = %s"
                params = [titulo, genero, ano, id]

            cursor = conn.cursor()
            cursor.execute(sql_update, params)
            conn.commit()
            conn.close()
            return redirect(url_for("listar_filmes"))

        cursor = conn.cursor(cursor_factory=RealDictCursor)
        sql = "SELECT * FROM filmes WHERE id = %s"
        params = [id]
        cursor.execute(sql, params)
        filme = cursor.fetchone()
        conn.close()

        if filme is None:
            return redirect(url_for("listar_filmes"))
        return render_template("editar_filme.html", filme=filme)
    except Exception as ex:
        print('erro: ', str(ex))
        return jsonify({"message": "erro ao editar filme"}), 500


@app.route("/deletar/<int:id>", methods=["POST"])
@login_required
def deletar_filme(id):
    try:
        conn = get_connection()

        # Busca a imagem para deletar do disco
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute("SELECT url_capa FROM filmes WHERE id = %s", [id])
        filme = cursor.fetchone()
        if filme and filme['url_capa']:
            delete_upload(filme['url_capa'])

        cursor = conn.cursor()
        sql = "DELETE FROM filmes WHERE id = %s"
        params = [id]
        cursor.execute(sql, params)
        conn.commit()
        conn.close()
        return redirect(url_for("listar_filmes"))
    except Exception as ex:
        print('erro: ', str(ex))
        return jsonify({"message": "erro ao deletar filme"}), 500


@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        if email in users and check_password_hash(users[email], password):

            session["user"] = email

            return redirect(url_for("listar_filmes"))
        else:
            return render_template("login.html", erro="E-mail ou senha inválidos")

    return render_template("login.html", erro=None)


@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("login"))


if __name__ == '__main__':
    app.run(debug=True)