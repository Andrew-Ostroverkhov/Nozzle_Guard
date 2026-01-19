from nozzle_monitor_layer_based import LayerNozzleMonitor
monitor = LayerNozzleMonitor('reference_nozzle.jpg', '8351094971:AAHpzijItsLR-g5ix0umaPx-TAvPYbXNMKI', '-5027965561')
result = monitor.analyze_layer_image('test.jpg', 1)
print(result['condition'].name)