package io.papermc.paper.inventory.recipe;

import java.util.List;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.ItemStackTemplate;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.crafting.CraftingBookCategory;
import net.minecraft.world.item.crafting.CraftingInput;
import net.minecraft.world.item.crafting.CraftingRecipe;
import net.minecraft.world.item.crafting.Ingredient;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.ShapelessRecipe;
import org.bukkit.support.environment.VanillaFeature;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

@VanillaFeature
class LeafShapelessRecipeTest {

    @Test
    void overlappingChoicesAreIndependentOfGridOrder() {
        final Ingredient either = Ingredient.of(Items.STONE, Items.DIRT);
        final Ingredient stone = Ingredient.of(Items.STONE);
        for (final List<Ingredient> choices : List.of(List.of(either, stone), List.of(stone, either))) {
            final ShapelessRecipe recipe = new ShapelessRecipe(
                new Recipe.CommonInfo(true),
                new CraftingRecipe.CraftingBookInfo(CraftingBookCategory.MISC, ""),
                new ItemStackTemplate(Items.DIAMOND),
                choices
            );
            assertTrue(recipe.matches(CraftingInput.of(2, 1, List.of(new ItemStack(Items.STONE), new ItemStack(Items.DIRT))), null));
            assertTrue(recipe.matches(CraftingInput.of(2, 1, List.of(new ItemStack(Items.DIRT), new ItemStack(Items.STONE))), null));
            assertFalse(recipe.matches(CraftingInput.of(2, 1, List.of(new ItemStack(Items.DIRT), new ItemStack(Items.DIRT))), null));
        }
    }
}
