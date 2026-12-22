"""The database tables."""
from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, utcnow

MEALS = ("breakfast", "lunch", "dinner", "snacks")
# These have a section of their own in the diary, so that it can tell what came from food
SUPPLEMENTS = "supplements"
SECTIONS = (*MEALS, SUPPLEMENTS)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    is_admin: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class UserSession(Base):
    """A signed-in browser. Only a hash of its cookie is kept."""
    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime]


class ApiToken(Base):
    """Lets a phone app send health data without signing in. Only a hash is kept."""
    __tablename__ = "api_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str]
    token_hash: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    last_used_at: Mapped[Optional[datetime]]
    # What the last delivery held, such as "3 step counts, 1 weight"
    last_summary: Mapped[Optional[str]]
    # The iPhone app's key also gets to see what was eaten, to add it to Apple Health
    reads_diary: Mapped[bool] = mapped_column(default=False)


class UserProfile(Base):
    """What someone's targets are worked out from, and their display settings."""
    __tablename__ = "profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    sex: Mapped[Optional[str]]
    birth_date: Mapped[Optional[date]]
    height_cm: Mapped[Optional[float]]
    weight_kg: Mapped[Optional[float]]
    activity: Mapped[str] = mapped_column(default="light")
    goal: Mapped[str] = mapped_column(default="maintain")
    life_stage: Mapped[str] = mapped_column(default="none")
    protein_pct: Mapped[float] = mapped_column(default=20)
    carbs_pct: Mapped[float] = mapped_column(default=50)
    fat_pct: Mapped[float] = mapped_column(default=30)
    units: Mapped[str] = mapped_column(default="us")
    timezone: Mapped[str] = mapped_column(default="UTC")
    use_phone_activity: Mapped[bool] = mapped_column(default=False)
    use_phone_weight: Mapped[bool] = mapped_column(default=True)
    # False until someone has filled in or skipped the welcome page
    welcomed: Mapped[bool] = mapped_column(default=False)
    # What someone doesn't eat, so that it isn't suggested: a diet from diets.DIETS, what they're
    # allergic to or avoid from diets.AVOIDABLE, and other foods in their own words
    diet: Mapped[str] = mapped_column(default="everything")
    avoid: Mapped[list[str]] = mapped_column(JSON, default=list)
    avoid_words: Mapped[list[str]] = mapped_column(JSON, default=list)


class TargetOverride(Base):
    """A target or limit someone set by hand."""
    __tablename__ = "target_overrides"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    nutrient: Mapped[str] = mapped_column(primary_key=True)
    target: Mapped[Optional[float]]
    limit: Mapped[Optional[float]] = mapped_column("upper_limit")


class Food(Base):
    """
    Anything you can log: USDA foods, scanned products, your own foods, and recipes.

    Foods and recipes are shared by everyone on the server. Deleting one only
    hides it, so recipes and diaries that use it keep working.
    """
    __tablename__ = "foods"
    __table_args__ = (
        UniqueConstraint("source", "source_ref"),
        CheckConstraint("base_unit IN ('g', 'ml', 'serving')", name="base_unit_is_known"),
        Index("ix_foods_source_hidden", "source", "hidden"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # "usda", "openfoodfacts", "usda_branded", "custom", or "recipe"
    source: Mapped[str]
    source_ref: Mapped[Optional[str]]
    name: Mapped[str]
    brand: Mapped[Optional[str]]
    category: Mapped[Optional[str]]
    # Other names to find it by
    aliases: Mapped[Optional[str]]
    barcode: Mapped[Optional[str]] = mapped_column(index=True)
    # Nutrients are per 100 of this unit: "g", "ml", or "serving" when nobody
    # knows what a serving weighs
    base_unit: Mapped[str] = mapped_column(default="g")
    nutrients: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    # Recipes only: nutrients that some ingredients have no data for, so the
    # amount is at least this much
    incomplete: Mapped[list[str]] = mapped_column(JSON, default=list)
    # A vitamin pill or a powder, say, which goes under Supplements in the diary
    supplement: Mapped[bool] = mapped_column(default=False)
    # Scanned products only: whether someone has gone over the numbers that came from the online database
    checked: Mapped[bool] = mapped_column(default=False)
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    hidden: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    servings: Mapped[list["Serving"]] = relationship(
        back_populates="food", cascade="all, delete-orphan", order_by="Serving.position", lazy="selectin"
    )
    recipe: Mapped[Optional["Recipe"]] = relationship(
        back_populates="food", cascade="all, delete-orphan", foreign_keys="Recipe.food_id"
    )


class Serving(Base):
    """A household measure of a food, such as "cup, chopped"."""
    __tablename__ = "servings"

    id: Mapped[int] = mapped_column(primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), index=True)
    label: Mapped[str]
    # Weight of one, in the food's base unit
    grams: Mapped[float]
    # How many to suggest, such as 10 for "sprigs"
    default_amount: Mapped[float] = mapped_column(default=1)
    position: Mapped[int] = mapped_column(default=0)

    food: Mapped[Food] = relationship(back_populates="servings")


class Recipe(Base):
    """The recipe behind a food whose source is "recipe"."""
    __tablename__ = "recipes"

    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), primary_key=True)
    servings: Mapped[float] = mapped_column(default=1)
    # What the finished dish weighs. Without it, that's the ingredients' total.
    cooked_weight_g: Mapped[Optional[float]]
    notes: Mapped[Optional[str]]
    # For recipes from Mealie
    mealie_id: Mapped[Optional[str]] = mapped_column(index=True)
    mealie_slug: Mapped[Optional[str]]
    mealie_updated_at: Mapped[Optional[str]]
    # True when the nutrients came from the recipe's own nutrition facts
    from_label: Mapped[bool] = mapped_column(default=False)

    food: Mapped[Food] = relationship(back_populates="recipe", foreign_keys=[food_id])
    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        back_populates="recipe", cascade="all, delete-orphan", order_by="RecipeIngredient.position"
    )


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"

    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.food_id", ondelete="CASCADE"), index=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id"), index=True)
    position: Mapped[int] = mapped_column(default=0)
    amount: Mapped[float]
    unit: Mapped[str]
    unit_grams: Mapped[float]
    # The line it came from, such as "1/3 cup all purpose flour"
    original_text: Mapped[Optional[str]]

    recipe: Mapped[Recipe] = relationship(back_populates="ingredients")
    food: Mapped[Food] = relationship()

    @property
    def grams(self) -> float:
        return self.amount * self.unit_grams


class DiaryEntry(Base):
    """
    Something someone ate.

    Its nutrients are a copy made when it was logged, so changing a food or
    recipe later doesn't quietly change the past.
    """
    __tablename__ = "diary_entries"
    __table_args__ = (Index("ix_diary_entries_user_day", "user_id", "day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    day: Mapped[date]
    # One of SECTIONS
    meal: Mapped[str]
    position: Mapped[int] = mapped_column(default=0)
    food_id: Mapped[Optional[int]] = mapped_column(ForeignKey("foods.id", ondelete="SET NULL"), index=True)
    name: Mapped[str]
    brand: Mapped[Optional[str]]
    amount: Mapped[float]
    unit: Mapped[str]
    unit_grams: Mapped[float]
    # What unit_grams is in: "g", "ml", or "serving" when the weight isn't known
    base_unit: Mapped[str] = mapped_column(default="g")
    nutrients: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    incomplete: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    @property
    def grams(self) -> float:
        return self.amount * self.unit_grams


class HealthSample(Base):
    """A step count, weight, or energy reading from a phone."""
    __tablename__ = "health_samples"
    __table_args__ = (
        UniqueConstraint("user_id", "metric", "external_id"),
        Index("ix_health_samples_user_metric_day", "user_id", "metric", "day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # "steps" (count), "active_energy" (kcal), or "weight" (kg)
    metric: Mapped[str]
    # The phone's ID for it, or one made from its time, so sending it again updates it
    external_id: Mapped[str]
    day: Mapped[date]
    start_at: Mapped[datetime]
    end_at: Mapped[datetime]
    value: Mapped[float]
    source: Mapped[Optional[str]]


class Workout(Base):
    """A workout from a phone."""
    __tablename__ = "workouts"
    __table_args__ = (
        UniqueConstraint("user_id", "external_id"),
        Index("ix_workouts_user_day", "user_id", "day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    external_id: Mapped[str]
    day: Mapped[date]
    name: Mapped[str]
    start_at: Mapped[datetime]
    end_at: Mapped[datetime]
    energy_kcal: Mapped[Optional[float]]
    distance_m: Mapped[Optional[float]]
    source: Mapped[Optional[str]]


class MealieMatch(Base):
    """The food someone picked for a Mealie ingredient, to suggest it next time."""
    __tablename__ = "mealie_matches"

    # The ingredient's name in Mealie, in lowercase
    name: Mapped[str] = mapped_column(primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"))
    # Grams in one of a unit the food has no measure for, such as {"pack": 14}
    unit_grams: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)


class AppState(Base):
    """Facts about this installation, such as which food data it has loaded."""
    __tablename__ = "app_state"

    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)


# --- AI assistants, which connect over MCP ---

class AssistantClient(Base):
    """
    An AI app that can ask to be connected. Apps that register themselves get
    a random ID. Others, like Claude, are known by the address of a document
    that describes them, which is then their ID.
    """
    __tablename__ = "assistant_clients"

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    redirect_uris: Mapped[list[str]] = mapped_column(JSON)
    # How the app proves who it is when it gets its tokens: none, client_secret_post, or client_secret_basic
    auth_method: Mapped[str] = mapped_column(default="none")
    secret_hash: Mapped[Optional[str]]
    website: Mapped[Optional[str]]
    # True for an app that described itself at its ID's address
    described: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    # When that description was last read
    checked_at: Mapped[datetime] = mapped_column(default=utcnow)


class AssistantConnection(Base):
    """An AI app that someone connected, by signing in from it or with a key they made."""
    __tablename__ = "assistant_connections"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("assistant_clients.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str]
    # Whether it may log food and add to the Mealie meal plan, or only read
    can_change: Mapped[bool] = mapped_column(default=False)
    # A key someone made for an app that can't sign in. Only a hash is kept.
    key_hash: Mapped[Optional[str]] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    last_used_at: Mapped[Optional[datetime]]


class AssistantToken(Base):
    """What a connected app signs in with: an access token for an hour, or a refresh token to get the next one."""
    __tablename__ = "assistant_tokens"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("assistant_connections.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str]
    expires_at: Mapped[datetime]


class AssistantRequest(Base):
    """
    An app asking to be connected, while someone decides. After a yes, it
    holds the code that the app swaps for its tokens.
    """
    __tablename__ = "assistant_requests"

    id: Mapped[str] = mapped_column(primary_key=True)
    client_id: Mapped[str] = mapped_column(ForeignKey("assistant_clients.id", ondelete="CASCADE"))
    redirect_uri: Mapped[str]
    state: Mapped[Optional[str]]
    code_challenge: Mapped[str]
    # Where the app means to use the tokens, if it said
    resource: Mapped[Optional[str]]
    # The address the app asked at, which says who answered (RFC 9207)
    issuer: Mapped[str]
    # Whether it asked to make changes
    wants_changes: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    can_change: Mapped[bool] = mapped_column(default=False)
    code_hash: Mapped[Optional[str]] = mapped_column(unique=True)
    code_expires_at: Mapped[Optional[datetime]]
