from django import forms

from stores.forms import StoreModelForm

from .models import Brand, Category, Product, Review


class CategoryChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, category):
        return f"{category.department.aisle}. {category.department}: {category}"


class ProductForm(StoreModelForm):
    category = CategoryChoiceField(queryset=Category.objects.none())

    class Meta:
        model = Product
        fields = [
            "name",
            "p_sku",
            "category",
            "brand",
            "variant",
            "unit_size",
            "description",
            "price",
            "mrp",
            "quantity",
            "location",
            "action",
            "image",
            "is_active",
            "is_featured",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "price": forms.NumberInput(attrs={"min": 1, "step": "0.01"}),
            "mrp": forms.NumberInput(attrs={"min": 0, "step": "0.01"}),
            "quantity": forms.NumberInput(attrs={"min": 0}),
            "unit_size": forms.TextInput(attrs={"placeholder": "500 g, 1 L, Pack of 4"}),
            "location": forms.TextInput(attrs={"placeholder": "Aisle, shelf or zone"}),
            "action": forms.TextInput(attrs={"placeholder": "Restock, audit, dispatch"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.select_related("department")
        self.fields["brand"].queryset = Brand.objects.all()

    def clean_quantity(self):
        quantity = self.cleaned_data["quantity"]
        if quantity < 0:  # the widget's min=0 is only enforced by the browser
            raise forms.ValidationError("Quantity cannot be negative.")
        return quantity

    def clean_price(self):
        price = self.cleaned_data["price"]
        if price <= 0:
            raise forms.ValidationError("Enter a selling price above zero.")
        return price

    def clean(self):
        data = super().clean()
        price, mrp = data.get("price"), data.get("mrp")
        if price and mrp and mrp < price:
            self.add_error("mrp", "The MRP cannot be lower than the selling price.")
        elif price and not mrp:
            data["mrp"] = price
        return data


class ReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(
        coerce=int,
        choices=[
            (5, "5 stars, excellent"),
            (4, "4 stars, good"),
            (3, "3 stars, okay"),
            (2, "2 stars, poor"),
            (1, "1 star, bad"),
        ],
    )

    class Meta:
        model = Review
        fields = ["rating", "comment"]
        widgets = {"comment": forms.Textarea(attrs={"rows": 3})}
