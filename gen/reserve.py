# gen/reserve.py
import in_out.reader as reader

class RerserveRequirementLoad:
    def __init__(self):
        self.archivo = 'data/datos.xlsx'
        self.hoja = 'reserva'  # <- si tu Excel usa otro nombre de hoja, cámbialo acá

    def get(self, column, keys=None):
        if keys is not None:
            periods = reader.get_column(self.archivo, self.hoja, 'periods')
            # normalizamos a string para hacer match robusto
            as_str = [str(x) for x in periods]
            i = as_str.index(str(keys))
            return reader.get_column(self.archivo, self.hoja, column)[i]
        else:
            return reader.get_column(self.archivo, self.hoja, column)

    def requirement_per_node(self, node, time):
        # columnas con formato "_<nodo>" (ej. "_3")
        return float(self.get(f'_{node}', str(time)))
