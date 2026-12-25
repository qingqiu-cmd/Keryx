# keryx variant 3
callbacks = []
for i in range(3):
    callbacks.append(lambda: i)
print([fn() for fn in callbacks])
