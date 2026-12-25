callbacks = []
for i in range(3):
    callbacks.append(lambda i=i: i)
print([fn() for fn in callbacks])
