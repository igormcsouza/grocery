import aws_cdk as cdk

from stack import GroceryStack

app = cdk.App()
GroceryStack(app, "Grocery")  # account and region come from your AWS profile; everything else from context (-c)
app.synth()
