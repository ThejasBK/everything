import numpy as np

num_samples = 100000

rng = np.random.default_rng()

for i in (100, 10000, 1000000):
    num_samples = i
    arr = []
    for j in range(50):
        x = rng.uniform(-0.5, 0.5, num_samples)
        y = rng.uniform(-0.5, 0.5, num_samples)

        inside_circle = (x**2 + y**2) <= 0.25
        pi_estimate = 4 * np.sum(inside_circle) / num_samples

        # print(f"Estimated Pi: {pi_estimate}")
        arr.append(pi_estimate)

    print(np.std(arr), arr, np.mean(arr))