import in_out.reader as reader

def _find_idx(archivo, hoja, key):
    periods = reader.get_column(archivo, hoja, 'periods')
    as_str  = [str(x) for x in periods]
    return as_str.index(str(key))

class RerserveRequirementLoad:
    def __init__(self, sheet):
        self.archivo = 'data/datos.xlsx'
        self.hoja    = sheet

    def get(self, column, keys=None):
        if keys is not None:
            i = _find_idx(self.archivo, self.hoja, keys)
            return reader.get_column(self.archivo, self.hoja, column)[i]
        return reader.get_column(self.archivo, self.hoja, column)

    def requirement_per_node(self, node, time):
        return float(self.get(f'_{node}', time))

# ---- Aliases para no romper setup.py antiguos ----
class RerserveRequirementLoad_up(RerserveRequirementLoad):
    def __init__(self): super().__init__('reserva_subida')

class RerserveRequirementLoad_down(RerserveRequirementLoad):
    def __init__(self): super().__init__('reserva_bajada')
