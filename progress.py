
tasks = {
    "Milestone 1": True,
    "Milestone 2": True,
    "Milestone 3": True,
    "Dataset preparation": True,
    "Model training": True,
    "Backend API": False,
    "Frontend dashboard": False,
    "Database integration": False,
    "Final testing": False,
}

completed = sum(tasks.values())
total = len(tasks)

percentage = (completed / total) * 100

print(f"Project Completion: {percentage:.1f}%")
print(f"Completed: {completed}/{total} tasks")
