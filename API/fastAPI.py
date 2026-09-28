from fastapi import FastAPI
from pydantic import BaseModel
#creating app
app = FastAPI()

class Car(BaseModel):
    name: str
    price: float

items = {}

@app.get("/cars")
def read_root():
    return {"Hello": "World"}

@app.get("/cars/{car_id}")
def read_item(car_id: int, q: str = None):
    return {"car_id": car_id, "q": q}

@app.post("/cars")
def create_item(item: dict):
    car = Car(name=item.get("name"), price=item.get("price"))
    items[car.name] = car
    return {"item_name": car.name, "item_price": car.price}

@app.put("/cars/{car_id}")
def update_item(car_id: int, item: dict):
    car = items.get(car_id)
    if car:
        car.name = item.get("name")
        car.price = item.get("price")
    return {"car_id": car_id, "item_name": car.name, "item_price": car.price}

@app.delete("/cars/{car_id}")
def delete_item(car_id: int):
    car = items.get(car_id)
    if car:
        del items[car.name]
    return {"car_id": car_id, "message": "Instance deleted successfully"}