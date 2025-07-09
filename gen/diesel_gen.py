import in_out.reader as reader

class ConvGen:
    def __init__(self):
        self.archivo = 'data/datos.xlsx'
        self.hoja = 'Generador_Diesel'

    def get(self, column, keys= None):
        if keys:
            i = reader.get_column(self.archivo, self.hoja, 'name').index(keys)
            return reader.get_column(self.archivo, self.hoja, column)[i]
        else:
            return reader.get_column(self.archivo, self.hoja, column)

    def get_names(self, keys= None):
        return self.get('name', keys)
    
    def get_power(self, keys= None):
        power = list(self.get('Potencia', keys))
        power_float = [float(x) for x in power]
        return min(power_float), max(power_float)
    
    def get_nodes(self, keys= None):
        nodes = list(self.get('nodo', keys))
        node_list = [x  for x in nodes if x!= '0' ]
        return node_list
    
    def get_cost_diesel(self, keys= None):
        costos = list(self.get('costo', keys))
        costos = [float(x) for x in costos]
        return max(costos)