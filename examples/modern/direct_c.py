def square(x):
    return x*x

def weighted(values, scale):
    total = 0
    for x in values:
        total += square(x) * scale
    return total

def adjust(x, bias):
    if x > 0:
        value = x + bias
    else:
        value = bias - x
    return value * 2 + (10 // x if x != 0 else 0)

def triangular(n):
    i = n
    total = 0
    while i > 0:
        total = total + i
        i = i - 1
    return total + 0

def range_total(start, stop, step):
    result = 0
    for i in range(start, stop, step):
        result += i
    return result + 0
