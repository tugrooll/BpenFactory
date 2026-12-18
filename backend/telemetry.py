import os
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

class InfluxWriter:
    def __init__(self):
        self.url = os.getenv('INFLUX_URL', 'http://localhost:8086')
        self.token = os.getenv('INFLUX_TOKEN', 'my-super-secret-token')
        self.org = os.getenv('INFLUX_ORG', 'lecture')
        self.bucket = os.getenv('INFLUX_BUCKET', 'factory')
        self.client = None
        self.write = None
        if os.getenv('INFLUX_ENABLED', 'false').lower() == 'true':
            self.client = InfluxDBClient(url=self.url, token=self.token, org=self.org)
            self.write = self.client.write_api(write_options=SYNCHRONOUS)

    def send(self, snapshot):
        if not self.write:
            return False
        for machine in snapshot['machines']:
            point = (
                Point('machine')
                .tag('line', 'A')
                .tag('machine_id', machine['id'])
                .field('temperature', float(machine['temperature']))
                .field('parts_total', int(snapshot['inspected']))
                .field('good_pens', int(snapshot['good_pens']))
                .field('defective_pens', int(snapshot['defective_pens']))
                .field('state', str(machine['state']))
                .field('availability', float(snapshot['availability']))
                .field('performance', float(snapshot['performance']))
                .field('quality', float(snapshot['quality']))
                .field('oee', float(snapshot['oee']))
            )
            self.write.write(bucket=self.bucket, record=point)
        return True

    def close(self):
        if self.client:
            self.client.close()
