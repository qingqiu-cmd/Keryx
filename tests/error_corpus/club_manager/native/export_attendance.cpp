#include <iostream>
#include <string>
#include <vector>

struct Attendee {
    std::string name;
    int age;
};

int count_adult_attendees(const std::vector<Attendee>& attendees) {
    int count = 0;
    for (int i = 0; i < attendees.size(); ++i) {
        if (attendees[i].age >= 18) {
            count++;
        }
    }
    return count;
}

int main() {
    std::vector<Attendee> attendees = {{"小明", 18}, {"小红", 17}, {"小刚", 20}};
    std::cout << "成人人数: " << count_adult_attendees(attendees) << std::endl;

    int* bonus = new int;
    std::cout << "bonus: " << *bonus << std::endl;
    // TODO: delete bonus;

    return 0;
}

printf("exported %d attendees\n", 0);
