# Selling a fixed number of hotel rooms

When to stop selling, how far past capacity to go, and the least a room should earn, on 119,390 real
bookings of two Portuguese hotels (Antonio, de Almeida and Nunes, 2019, CC BY 4.0).

The requests that arrived for nights between January and August 2017 are replayed one by one, with
their real prices, lengths of stay, cancellations and no-shows, against each booking rule.

## What comes out

- **The capacity is not in the file, but it shows.** Occupancy hits a wall: 225 rooms in the city
  hotel, 184 in the resort. If the 32 thousand repeated rows are dropped, as is tempting, the wall
  disappears: they are rooms of the same group, not errors.
- **Columns filled in at check-in inflate the cancellation model.** Country, parking, special
  requests, booking changes and the room assigned raise the AUC from 0.82 to 0.90. The safe model
  leaves them out.
- **Groups cancel together.** The surprises of two bookings of the same block correlate at 0.86. Taking
  bookings as independent, a 90% band for guests one week ahead covers 52% of city-hotel nights.
- **A spreadsheet rule beats the model close to the date in the city hotel** (mean error of 3.1
  rooms against 5.9 one week ahead). The model wins from 30 days out, and at every horizon in the
  resort.
- **Neither hotel sold much past capacity.** The books reached capacity on 105 of 243 nights in the
  city hotel; the empty rooms left on those nights are worth 1.0% of revenue (0.6% in the resort).
- **Control pays when rooms are scarce.** With 80% of the rooms for sale, overbooking by the model plus a
  minimum price per night earns 6.0% (4.9 to 7.0) more than stopping at capacity in the city hotel and
  6.7% (5.3 to 8.2) in the resort. With all rooms for sale there is little to control, and the same
  rule loses 1.0% in the city hotel.
- **Always selling 10% more loses money** once rooms are scarce.

The file holds only bookings that were accepted. It does not show who was refused, nor how demand
reacts to price. The dynamic-price section therefore takes the price response as an input.

## Layout

- `lastroom/data.py`: bookings as integer dates, occupancy, capacity, peak of the books.
- `lastroom/shows.py`: chance that a booking on the books becomes a guest, refitted through time.
- `lastroom/nights.py`: from bookings to guests per night, with the spread of blocks.
- `lastroom/demand.py`: guests still to come by arrival date, length of stay and price band.
- `lastroom/control.py`: overbooking, EMSR-b, network bid prices, the day-by-day replay and the
  hindsight bound.
- `lastroom/price.py`: dynamic price with few rooms left.
- `scripts/run_sections.py`: every number, written to `results/`.
- `app/`: the page's interactive part.

## Run

```
pip install -e ".[dev]"
python -c "from lastroom.data import download; download('data')"
python -m scripts.run_sections data      # about 10 minutes on 8 cores
python -m scripts.export_app data
pytest
```

The data file (16 MB) is not stored here; `download` takes the copy published by TidyTuesday.
