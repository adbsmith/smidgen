"""What the API accepts. Pydantic turns anything else away with a 422 error."""
from datetime import date
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from .nutrients import BY_KEY

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Username = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Amount = Annotated[float, Field(gt=0, le=100_000)]
Grams = Annotated[float, Field(gt=0, le=1_000_000)]
Meal = Literal["breakfast", "lunch", "dinner", "snacks", "supplements"]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


def check_nutrients(value: dict[str, float]) -> dict[str, float]:
    unknown = value.keys() - BY_KEY.keys()
    if unknown:
        raise ValueError(f"unknown nutrients: {', '.join(sorted(unknown))}")
    if any(amount < 0 for amount in value.values()):
        raise ValueError("amounts can't be negative")
    return value


# --- Accounts ---

class SignIn(Body):
    username: Username
    password: str = Field(min_length=1, max_length=200)


class NewUser(SignIn):
    is_admin: bool = False


class NewPassword(Body):
    password: str = Field(min_length=1, max_length=200)


class ChangePassword(NewPassword):
    current_password: str = Field(min_length=1, max_length=200)


class UserChange(Body):
    is_admin: bool


# --- Profile and targets ---

class ProfileChange(Body):
    sex: Optional[Literal["male", "female"]] = None
    birth_date: Optional[date] = None
    height_cm: Optional[float] = Field(None, ge=100, le=250)
    weight_kg: Optional[float] = Field(None, ge=25, le=400)
    activity: Literal["sedentary", "light", "moderate", "very"] = "light"
    goal: Literal["lose_faster", "lose", "maintain", "gain", "gain_faster"] = "maintain"
    life_stage: Literal["none", "pregnant", "breastfeeding"] = "none"
    protein_pct: float = Field(20, ge=0, le=100)
    carbs_pct: float = Field(50, ge=0, le=100)
    fat_pct: float = Field(30, ge=0, le=100)
    units: Literal["us", "metric"] = "us"
    timezone: str = Field("UTC", max_length=64)
    use_phone_activity: bool = False
    use_phone_weight: bool = True

    @model_validator(mode="after")
    def macros_add_up(self):
        if abs(self.protein_pct + self.carbs_pct + self.fat_pct - 100) > 0.5:
            raise ValueError("protein, carbohydrate, and fat have to add up to 100%")
        return self


class TargetChange(Body):
    target: Optional[float] = Field(None, gt=0, le=1_000_000)
    limit: Optional[float] = Field(None, gt=0, le=1_000_000)

    @model_validator(mode="after")
    def limit_above_target(self):
        if self.target and self.limit and self.limit < self.target:
            raise ValueError("the most has to be higher than the least")
        return self


class DietChange(Body):
    diet: Literal["everything", "pescatarian", "vegetarian", "vegan"] = "everything"
    avoid: list[Literal[
        "milk", "egg", "fish", "shellfish", "tree_nut", "peanut", "wheat", "gluten", "soy", "sesame", "pork", "beef",
    ]] = Field(default_factory=list, max_length=12)
    # Other foods, in someone's own words
    words: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]] = Field(
        default_factory=list, max_length=20,
    )

    @field_validator("words")
    @classmethod
    def once_each(cls, words: list[str]) -> list[str]:
        seen: set[str] = set()
        result = []
        for word in words:
            word = " ".join(word.split())
            if word.lower() not in seen:
                seen.add(word.lower())
                result.append(word)
        return result


class AssistantKeyIn(Body):
    """A key for an AI app that can't sign in"""
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    can_change: bool = False


class AssistantAnswer(Body):
    """Whether to connect an app that asked, and whether it may make changes"""
    allow: bool
    can_change: bool = False


# --- Foods ---

class ServingIn(Body):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    grams: Grams
    default_amount: float = Field(1, gt=0, le=10_000)


class FoodIn(Body):
    name: Name
    brand: Optional[ShortText] = None
    barcode: Optional[str] = Field(None, max_length=20)
    # "serving" is for foods nobody knows the weight of
    base_unit: Literal["g", "ml", "serving"] = "g"
    supplement: bool = False
    # Per 100 of the base unit
    nutrients: dict[str, float]
    servings: list[ServingIn] = Field(default_factory=list, max_length=30)

    _nutrients = field_validator("nutrients")(check_nutrients)


class FoodChange(FoodIn):
    # Correct what's already been logged with it, too
    update_diary: bool = False


class SeenFood(Body):
    """One food in a meal, as an iPhone makes it out from a photo or from what someone says"""
    name: Name
    amount: Amount
    # Such as "cup", "slice", or "piece". Empty if nobody said.
    unit: str = Field("", max_length=50)
    # What all of it weighs together, if the phone has an idea
    grams: Optional[Grams] = None


class MealToMatch(Body):
    """What an iPhone made out, what someone said, or both"""
    foods: list[SeenFood] = Field([], max_length=50)
    # With these, the amounts in "foods" are what someone said rather than what a camera saw
    words: str = Field("", max_length=1000)

    @model_validator(mode="after")
    def has_something(self):
        if not self.foods and not self.words.strip():
            raise ValueError("say what was in the meal")
        return self


class LabelLine(Body):
    """A piece of text on a photo of a label, the way an iPhone read it"""
    text: str = Field(max_length=2000)
    # x and y of its top left, top right, bottom right, and bottom left corner
    corners: list[float] = Field(min_length=8, max_length=8)


class LabelIn(Body):
    """Everything that was read on a label, each time the iPhone looked at it"""
    looks: list[Annotated[list[LabelLine], Field(max_length=1000)]] = Field(min_length=1, max_length=4)


class IngredientIn(Body):
    food_id: int
    amount: Amount
    unit: ShortText
    # The weight of one unit, for units the food doesn't have
    unit_grams: Optional[Grams] = None
    original_text: Optional[str] = Field(None, max_length=500)


class RecipeIn(Body):
    name: Name
    servings: float = Field(gt=0, le=1000)
    cooked_weight_g: Optional[Grams] = None
    notes: Optional[str] = Field(None, max_length=20_000)
    ingredients: list[IngredientIn] = Field(min_length=1, max_length=200)


class RecipeChange(RecipeIn):
    update_diary: bool = False


# --- Diary ---

class EntryIn(Body):
    meal: Meal
    food_id: int
    amount: Amount
    unit: ShortText


class FoodAmount(Body):
    food_id: int
    amount: Amount
    unit: ShortText


class MealIn(Body):
    """Several foods to log at once"""
    meal: Meal
    foods: list[FoodAmount] = Field(min_length=1, max_length=50)


class QuickEntryIn(Body):
    """Something logged with just its calories, or the few nutrients someone knows."""
    meal: Meal
    name: Name = "Quick entry"
    nutrients: dict[str, float]

    _nutrients = field_validator("nutrients")(check_nutrients)

    @field_validator("nutrients")
    @classmethod
    def has_calories(cls, value):
        if "energy" not in value:
            raise ValueError("enter the calories")
        return value


class EntryChange(Body):
    meal: Optional[Meal] = None
    day: Optional[date] = None
    amount: Optional[Amount] = None
    unit: Optional[ShortText] = None


class DeletedEntry(Body):
    """An entry that was just deleted, for undoing that."""
    meal: Meal
    position: int = 0
    food_id: Optional[int] = None
    name: Name
    brand: Optional[ShortText] = None
    amount: Amount
    unit: ShortText
    unit_grams: Grams
    base_unit: Literal["g", "ml", "serving"] = "g"
    nutrients: dict[str, float]
    incomplete: list[str] = Field(default_factory=list, max_length=100)

    _nutrients = field_validator("nutrients")(check_nutrients)


class CopyMeals(Body):
    from_day: date
    meal: Optional[Meal] = None
    # Leave out what's on the new day already
    only_missing: bool = False


# --- Phones ---

class NewToken(Body):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    reads_diary: bool = False


class FoodQuestion(Body):
    """What the iPhone app has put into Apple Health so far."""
    # The diary it came from, as the last answer called it
    diary: Optional[str] = None
    # The ID of each entry, with the version that's in there
    known: dict[int, int] = {}
    # Entries before this day are left as they are
    since: date
    # Where the phone is now
    timezone: str


# --- Mealie ---

class MealieImport(Body):
    """A Mealie recipe, once someone has checked its ingredients."""
    name: Name
    servings: float = Field(gt=0, le=1000)
    cooked_weight_g: Optional[Grams] = None
    ingredients: list[IngredientIn] = Field(min_length=1, max_length=200)
    # Ingredient names in Mealie and the food picked for each, to suggest next time
    matches: dict[str, int] = Field(default_factory=dict, max_length=200)


class MealieLabelImport(Body):
    """A Mealie recipe with the nutrition facts that came with it."""
    servings: float = Field(gt=0, le=1000)
