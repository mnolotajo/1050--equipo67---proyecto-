"""ClassMate AI: organizador académico con Gradio.

Clasifica un texto académico (mensaje de un profesor, aviso, apunte) en:
Tarea, Examen, Recordatorio o Tema de estudio, con zero-shot classification.
El resultado es una SUGERENCIA: el estudiante puede corregirla antes de guardarla.
"""
import os
import time

import gradio as gr
import spaces
from transformers import pipeline

# En un Space con ZeroGPU, Hugging Face define SPACES_ZERO_GPU: los modelos van a la GPU.
# En una computadora esa variable no existe: se quedan en la CPU.
DISPOSITIVO = "cuda" if os.getenv("SPACES_ZERO_GPU") else "cpu"

# Modelos del proyecto (README: DeBERTa como candidato, BGE-M3 como alternativa multilingüe)
MODELOS = {
    "DeBERTa v3 base (ligero, pensado para inglés)": "MoritzLaurer/deberta-v3-base-zeroshot-v2.0",
    "BGE-M3 (multilingüe, más pesado)": "MoritzLaurer/bge-m3-zeroshot-v2.0",
}

# Categoría que ve el usuario -> etiqueta que ve el modelo.
# Los modelos zero-shot suelen rendir mejor con etiquetas descriptivas; puedes cambiarlas y probar.
CATEGORIAS = {
    "Tarea": "a homework assignment to hand in",
    "Examen": "an exam or a test",
    "Recordatorio": "a reminder about a date or deadline",
    "Tema de estudio": "a topic or reading to study",
}
PLANTILLA = "This text is about {}."
UMBRAL = 0.50  # debajo de este puntaje avisamos que no estamos seguros

EJEMPLOS = [
    ["Recuerden entregar el reporte de la práctica 7 en GitHub el viernes antes de las 11 pm.", list(MODELOS)[0]],
    ["El examen parcial de Cálculo será el próximo martes a las 8:00 en el salón B12. Va todo el tema 3.", list(MODELOS)[0]],
    ["Mañana no hay clase de Física, pero no olviden que el jueves se cierra la inscripción a talleres.", list(MODELOS)[0]],
    ["Para la próxima semana lean el capítulo 5 sobre redes neuronales y repasen el concepto de backpropagation.", list(MODELOS)[0]],
]

# Los dos modelos se cargan una sola vez al arrancar la app (ZeroGPU lo pide así).
CLASIFICADORES = {
    nombre: pipeline("zero-shot-classification", model=ident, device=DISPOSITIVO)
    for nombre, ident in MODELOS.items()
}


@spaces.GPU(duration=20)
def clasificar(texto, modelo):
    if not texto or not texto.strip():
        raise gr.Error("Escribe o pega un mensaje académico.")

    clasificador = CLASIFICADORES[modelo]
    inicio = time.perf_counter()
    res = clasificador(
        texto,
        candidate_labels=list(CATEGORIAS.values()),
        hypothesis_template=PLANTILLA,
        multi_label=False,
    )
    segundos = time.perf_counter() - inicio

    inverso = {v: k for k, v in CATEGORIAS.items()}
    puntajes = {inverso[e]: float(s) for e, s in zip(res["labels"], res["scores"])}
    sugerida = inverso[res["labels"][0]]

    if puntajes[sugerida] < UMBRAL:
        aviso = f"⚠️ No estoy seguro ({puntajes[sugerida]:.0%}). Revisa la categoría con cuidado."
    else:
        aviso = "Es una sugerencia: revísala y corrígela si no corresponde."

    # Salidas: etiquetas con %, categoría propuesta (editable), aviso, tiempo, estado interno
    return puntajes, sugerida, aviso, f"{segundos:.2f} s", sugerida


def guardar(texto, sugerida, final, historial):
    if not texto or not texto.strip() or not sugerida:
        raise gr.Error("Primero clasifica un texto.")
    historial = historial + [[texto.strip(), sugerida, final, "Sí" if sugerida != final else "No"]]
    return historial, historial


def limpiar():
    return "", None, None, "", "", None


with gr.Blocks(title="ClassMate AI") as demo:
    gr.Markdown(
        "# 🎓 ClassMate AI\n"
        "Para estudiantes universitarios: pega un mensaje de un profesor, un aviso o un apunte "
        "y te sugiero si es **Tarea, Examen, Recordatorio o Tema de estudio**.\n\n"
        "⚠️ **El modelo puede equivocarse:** lo que ves es una sugerencia y tú decides la categoría final. "
        "No pegues datos personales ni confidenciales; la app no guarda nada al cerrarla."
    )

    sugerida_estado = gr.State("")
    historial_estado = gr.State([])

    with gr.Row():
        with gr.Column():
            texto = gr.Textbox(label="Mensaje o instrucción académica", lines=6,
                               placeholder="Ej.: El examen de Estadística es el lunes a las 10:00…")
            modelo = gr.Dropdown(choices=list(MODELOS), value=list(MODELOS)[0], label="Modelo")
            with gr.Row():
                limpiar_btn = gr.Button("Limpiar")
                clasificar_btn = gr.Button("Clasificar", variant="primary")
        with gr.Column():
            etiquetas = gr.Label(label="Lo que ve el modelo", num_top_classes=4)
            aviso = gr.Markdown()
            tiempo = gr.Textbox(label="Tiempo de respuesta", interactive=False)

    gr.Markdown("### ✏️ Revisa y corrige")
    with gr.Row():
        categoria_final = gr.Radio(choices=list(CATEGORIAS), label="Categoría final")
        guardar_btn = gr.Button("Guardar en mi lista")

    tabla = gr.Dataframe(
        headers=["Texto", "Sugerida por el modelo", "Categoría final", "¿La corregí?"],
        label="Mi lista organizada (se pierde al cerrar la app)",
        interactive=False,
        wrap=True,
    )

    gr.Examples(examples=EJEMPLOS, inputs=[texto, modelo], label="Ejemplos")

    clasificar_btn.click(
        clasificar,
        inputs=[texto, modelo],
        outputs=[etiquetas, categoria_final, aviso, tiempo, sugerida_estado],
    )
    guardar_btn.click(
        guardar,
        inputs=[texto, sugerida_estado, categoria_final, historial_estado],
        outputs=[tabla, historial_estado],
    )
    limpiar_btn.click(
        limpiar,
        outputs=[texto, etiquetas, categoria_final, aviso, tiempo, sugerida_estado],
    )

if __name__ == "__main__":
    demo.launch()
