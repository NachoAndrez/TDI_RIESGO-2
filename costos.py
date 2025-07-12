import matplotlib.pyplot as plt
import numpy as np

# Valores predefinidos para cada barra
valores = [1193.76, 1417.73, 4296.89, 5748.57]

# Etiquetas para cada barra
etiquetas_barras = [
    'Costo variable', 
    'Costo fijo', 
    'Con gestión de la demanda', 
    'Sin gestión de la demanda'
]

# Posiciones de las barras
x = np.array([0, 0.4, 1.5, 1.9])

# Colores para cada barra
colores = ['steelblue', 'darkorange', 'seagreen', 'crimson']

# Crear gráfico
fig, ax = plt.subplots(figsize=(10, 6))

# Dibujar cada barra individualmente con su etiqueta
barras = []
for xi, valor, color, etiqueta in zip(x, valores, colores, etiquetas_barras):
    barras_obj = ax.bar(xi, valor, width=0.35, color=color, label=etiqueta)
    barras.append(barras_obj)

# Agregar etiquetas numéricas sobre las barras con símbolo $
for grupo_barras in barras:
    for barra in grupo_barras:
        altura = barra.get_height()
        ax.annotate(f'${altura:,.0f}',  # Formato con separador de miles
                    xy=(barra.get_x() + barra.get_width() / 2, altura),
                    xytext=(0, 3),
                    textcoords="offset points",
                    ha='center', va='bottom')

# Configurar ejes
ax.set_ylabel('Costo ($)', fontsize=12)
ax.set_xticks([0.2, 1.7])
ax.set_xticklabels(['Conexión a la red', 'Sin conexión a la red'])
ax.grid(True, axis='y', linestyle='--', alpha=0.7)

# Mostrar leyenda en la parte inferior
ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.12), ncol=2)

# Guardar imagen
plt.tight_layout()
plt.savefig('costos.png', bbox_inches='tight')
plt.close()

