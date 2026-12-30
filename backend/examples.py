"""Small, deterministic, synthetic CSVs for the public read-only workspace."""

from backend.analysis import parse


def examples():
    school = ["Student,Subject,Score,Attendance"]
    for i in range(24):
        for j, subject in enumerate(["Mathematics", "Science", "History", "Literature"]):
            score = 48 + (i * 11 + j * 7) % 30 + (0, 5, 10, 15)[j]
            attendance = 79 + (i * 13 + j) % 22
            mark = "" if i == 8 and j == 2 else str(score)
            school.append(f"S{i + 1:02},{subject},{mark},{attendance}%")

    stock = ["SKU,Category,Warehouse,Units,Reorder level"]
    for i in range(48):
        category = ["Audio", "Cables", "Lighting", "Displays"][i % 4]
        warehouse = ["North", "Central", "South"][i % 3]
        stock.append(f"P{i+1:03},{category},{warehouse},{(i*17+9)%87},{10+i%12}")

    return {
        "school": ("Student performance", parse("\n".join(school).encode())),
        "stock": ("Warehouse inventory", parse("\n".join(stock).encode())),
    }
