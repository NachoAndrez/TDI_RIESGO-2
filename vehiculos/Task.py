import in_out.reader as reader
import vehiculos.EV as EV

class Task:
    def __init__(self):
        self.archivo_min = 'data/output_opt.csv'
        self.archivo_max = 'data/output_opt.csv'

    def get_task(self, archivo):
        return reader.read_csv(archivo)
    
    def get_summary_task(self, archivo):
        df = self.get_task(archivo)
    
        # Eliminamos la columna que ordena la secuencia dentro de cada intervalo
        df_temp = df.drop(columns=['extraction_number'])
        conteos = df_temp.value_counts().reset_index(name='n_trips')
        
        # Eliminamos la columna interval para reordenar secuencia final
        df_temp = conteos.drop(columns=['interval'])
        conteos = df_temp.value_counts().reset_index(name='n_tasks')
        conteos = conteos.sort_values(by=['vehicle_name', 'extraction_point']).reset_index(drop=True)
        conteos = conteos.drop(columns=['dump_point'])
        return conteos
    
    def get_task_per_EV(self, archivo, keys):
        summary= self.get_summary_task(archivo)
        return summary[summary['vehicle_name'] == keys].reset_index(drop=True)
    
    def get_task_max_per_EV(self, keys):
        task_max = self.get_task_per_EV(self.archivo_max, keys).drop(columns=['vehicle_name'])
        return task_max
    
    def get_task_min_per_EV(self, keys):
        task_max = self.get_task_per_EV(self.archivo_min, keys).drop(columns=['vehicle_name'])
        return task_max