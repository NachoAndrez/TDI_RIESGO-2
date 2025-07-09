import in_out.reader as reader

class Truck:
    def __init__(self):
        self.archivo = 'data/datos.xlsx'
        self.hoja = 'Trucks'

    def get(self, column, keys= None):
        if keys:
            i = reader.get_column(self.archivo, self.hoja, 'name').index(keys)
            return reader.get_column(self.archivo, self.hoja, column)[i]
        else:
            return reader.get_column(self.archivo, self.hoja, column)

    def get_names(self, keys= None):
        return self.get('name', keys)

    def get_charge_power(self, keys= None):
        return self.get('charge_power', keys)
    
    def get_battery_capacity(self, keys= None):
        return self.get('battery_capacity', keys)
    
    def get_min_soc(self, keys= None):
        return self.get('min_soc', keys)

    def get_node_conect(self, keys_list=None):
        nodes_conect = {}
        for i in keys_list:
            node = self.get('node_conect', i) 
            if node not in nodes_conect:
                nodes_conect[node] = []
            nodes_conect[node].append(i)
        return nodes_conect

    def get_eta_c(self, keys=None):
        return self.get('charge_efficiency', keys)

    def get_eta_d(self, keys=None):
        return self.get('discharge_efficiency', keys) 
    
