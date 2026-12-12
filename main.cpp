// EventFlow - C++17 business engine.
// The Python server communicates with this executable through stdin/stdout.
// Monetary values are integer piastres (100 piastres = 1 EGP).

#include <iostream>
#include <memory>
#include <string>
#include <vector>
#include <stdexcept>
#include <set>
#include <utility>

using namespace std;

// ============================================================
// 1. FACTORY METHOD - Creational design pattern
// ============================================================

// Abstract product: common interface for all tickets.
class Ticket {
public:
    virtual long long price() const = 0;
    virtual string kind() const = 0;
    virtual ~Ticket() = default;
};

// Concrete product: Standard ticket.
class StandardTicket final : public Ticket {
private:
    long long ticketPrice;

public:
    explicit StandardTicket(long long value) : ticketPrice(value) {}

    long long price() const override {
        return ticketPrice;
    }

    string kind() const override {
        return "Standard";
    }
};

// Concrete product: VIP ticket.
class VIPTicket final : public Ticket {
private:
    long long ticketPrice;

public:
    explicit VIPTicket(long long value) : ticketPrice(value) {}

    long long price() const override {
        return ticketPrice;
    }

    string kind() const override {
        return "VIP";
    }
};

// Abstract creator: declares the factory method.
class TicketCreator {
public:
    virtual unique_ptr<Ticket> create(long long price) const = 0;
    virtual ~TicketCreator() = default;
};

// Concrete creators decide which product to instantiate.
class StandardCreator final : public TicketCreator {
public:
    unique_ptr<Ticket> create(long long price) const override {
        return make_unique<StandardTicket>(price);
    }
};

class VIPCreator final : public TicketCreator {
public:
    unique_ptr<Ticket> create(long long price) const override {
        return make_unique<VIPTicket>(price);
    }
};

// ============================================================
// 2. DECORATOR - Structural design pattern
// ============================================================

// A decorator implements the same interface as the wrapped ticket.
// Each wrapper adds one optional service fee (e.g. parking or food).
// The original ticket type is preserved, and wrappers can be stacked.
class ServiceDecorator final : public Ticket {
private:
    unique_ptr<Ticket> baseTicket;
    long long serviceFee;

public:
    ServiceDecorator(unique_ptr<Ticket> ticket, long long fee)
        : baseTicket(move(ticket)), serviceFee(fee) {}

    long long price() const override {
        return baseTicket->price() + serviceFee;
    }

    string kind() const override {
        return baseTicket->kind();
    }
};

// ============================================================
// 3. STRATEGY - Behavioral design pattern
// ============================================================

// Common interface for interchangeable pricing algorithms.
class PricingStrategy {
public:
    virtual long long apply(long long price) const = 0;
    virtual ~PricingStrategy() = default;
};

// Concrete strategy: no discount.
class RegularPricing final : public PricingStrategy {
public:
    long long apply(long long price) const override {
        return price;
    }
};

// Concrete strategy: percentage discount on the base ticket price.
class DiscountPricing final : public PricingStrategy {
private:
    int percent;

public:
    explicit DiscountPricing(int value) : percent(value) {}

    long long apply(long long price) const override {
        // Round to the nearest piastre using integer arithmetic.
        return (price * (100 - percent) + 50) / 100;
    }
};

// ============================================================
// 4. OBSERVER - Behavioral design pattern
// ============================================================

// Abstract observer: receives a booking confirmation event.
class BookingObserver {
public:
    virtual void update(int ticketCount, long long total) = 0;
    virtual ~BookingObserver() = default;
};

// Concrete observer: produces the confirmation message.
// Python persists/distributes this message as part of the booking.
class NotificationObserver final : public BookingObserver {
public:
    void update(int ticketCount, long long total) override {
        cout << "NOTICE " << ticketCount
             << " ticket(s) confirmed. Total EGP "
             << total / 100 << '.'
             << (total % 100 < 10 ? "0" : "")
             << total % 100 << '\n';
    }
};

// Subject/publisher: maintains non-owning references to subscribers.
// Observers must remain alive while the publisher notifies them.
class BookingPublisher {
private:
    vector<BookingObserver*> observers;

public:
    void subscribe(BookingObserver& observer) {
        observers.push_back(&observer);
    }

    void confirmed(int ticketCount, long long total) {
        for (BookingObserver* observer : observers) {
            observer->update(ticketCount, total);
        }
    }
};

// ============================================================
// 5. MAIN PROGRAM - Integrates the four design patterns
// ============================================================
// Legacy request: quote/book count discount serviceFee
// Extended request: quote_addons/book_addons count discount feeCount fees...
// Each following seat record: seatId ticketType basePrice available
// Output format is consumed by server.py; do not add debug output to stdout.

int main() {
    try {
        string action;
        int count, discount;
        long long service;

        // Validate the request from the Python server.
        if (!(cin >> action >> count >> discount >> service) ||
            (action != "quote" && action != "book" &&
             action != "quote_addons" && action != "book_addons") ||
            count < 1 || count > 10 || discount < 0 || discount > 50 ||
            service < 0 || service > 10000000) {
            throw runtime_error("Invalid booking request");
        }

        // Read optional service fees, supporting both protocol versions.
        vector<long long> fees;

        if (action == "quote_addons" || action == "book_addons") {
            if (service > 4) {
                throw runtime_error("Too many add-ons");
            }

            for (int i = 0; i < service; ++i) {
                long long fee;
                if (!(cin >> fee) || fee <= 0 || fee > 10000000) {
                    throw runtime_error("Invalid add-on fee");
                }
                fees.push_back(fee);
            }

            action = action == "book_addons" ? "book" : "quote";
        } else if (service) {
            fees.push_back(service);
        }

        // STRATEGY: choose the pricing algorithm at runtime.
        unique_ptr<PricingStrategy> pricing;
        if (discount) {
            pricing = make_unique<DiscountPricing>(discount);
        } else {
            pricing = make_unique<RegularPricing>();
        }

        vector<pair<string, long long>> items;
        set<string> seatIds;
        long long total = 0;

        // Create and price every selected ticket.
        for (int i = 0; i < count; ++i) {
            string seatId, type;
            long long basePrice;
            int available;

            if (!(cin >> seatId >> type >> basePrice >> available) ||
                !seatIds.insert(seatId).second || available != 1 ||
                basePrice <= 0 || basePrice > 100000000) {
                throw runtime_error("Seat is unavailable or invalid");
            }

            // FACTORY METHOD: select the appropriate concrete creator.
            unique_ptr<TicketCreator> creator;
            if (type == "VIP") {
                creator = make_unique<VIPCreator>();
            } else if (type == "Standard") {
                creator = make_unique<StandardCreator>();
            } else {
                throw runtime_error("Invalid ticket type");
            }

            // Apply the pricing strategy and create the ticket product.
            auto ticket = creator->create(pricing->apply(basePrice));

            // DECORATOR: wrap the ticket once for each selected add-on.
            for (long long fee : fees) {
                ticket = make_unique<ServiceDecorator>(move(ticket), fee);
            }

            total += ticket->price();
            items.push_back({ticket->kind(), ticket->price()});
        }

        // Return the total and each ticket's final price to Python.
        cout << "OK " << total << '\n';
        for (const auto& item : items) {
            cout << item.first << ' ' << item.second << '\n';
        }

        // OBSERVER: produce a confirmation notice for booking requests.
        // Quotes do not generate notifications.
        if (action == "book") {
            NotificationObserver observer;
            BookingPublisher publisher;
            publisher.subscribe(observer);
            publisher.confirmed(count, total);
        }

        return 0;
    } catch (const exception& error) {
        cout << "ERROR " << error.what() << '\n';
        return 1;
    }
}
